"""Read-only convergence audit and append-only remediation output under .vibe/work/."""

from __future__ import annotations

import codecs
import errno
import os
import re
import stat
import tempfile
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Literal

from vibe.core.dag import glob_matches_path, parse_plan_dag_headers
from vibe.core.fs import ensure_within_root
from vibe.core.git_utils import (
    is_git_repo,
    list_repo_files,
    list_untracked_files,
    run_git,
    validate_git_ref,
)
from vibe.core.models import STATE_DIR, ConfigError, GitError, SafetyError

GapCategory = Literal["missing", "partial", "contradicts", "unrequested"]

_MAX_FILE_BYTES = 2 * 1024 * 1024
_READ_CHUNK_BYTES = 65536
_DISALLOWED_REPARSE_TAGS = frozenset({
    0xA0000003,  # IO_REPARSE_TAG_MOUNT_POINT (junction)
    0xA000000C,  # IO_REPARSE_TAG_SYMLINK
    0xA000001D,  # IO_REPARSE_TAG_LX_SYMLINK (WSL symlink)
})
_RETRYABLE_ERRNOS = frozenset({errno.EPERM, errno.EACCES, errno.EBUSY})
_WORK_DIR = "work"
_GLOB_CHARS = ("*", "?", "[")

_FENCE_MARKER_RE = re.compile(r"(`{3,}|~{3,})")
_LIST_ITEM_RE = re.compile(r"^( *)((?:[-*+]|\d+[.)])\s+)")
_ENFORCED_MARKER_RE = re.compile(r"<!--\s*enforced:(.*?)-->")
_FORBIDDEN_MARKER_RE = re.compile(r"<!--\s*forbidden:(.*?)-->")
_SYMBOL_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_CONTROL_CHAR_RE = re.compile(r"[\x00-\x1f\x7f-\x9f]")


@dataclass(frozen=True, slots=True)
class ConvergenceGap:
    """Single gap found by the convergence audit without raw source-line echoes."""

    category: GapCategory
    path: str
    marker: str | None
    message: str
    fix: str


@dataclass(frozen=True, slots=True)
class ConvergenceReport:
    """Deterministic convergence audit result for a spec file."""

    spec_rel: str
    converged: bool
    gaps: tuple[ConvergenceGap, ...]


def _to_rel_posix(safe_root: Path, safe_path: Path) -> str:
    return os.path.relpath(str(safe_path), str(safe_root)).replace("\\", "/")


def _sanitize_ascii_line(value: str) -> str:
    collapsed = _CONTROL_CHAR_RE.sub(" ", value)
    return collapsed.encode("ascii", errors="backslashreplace").decode("ascii")


def _is_disallowed_reparse_stat(st: os.stat_result) -> bool:
    reparse_tag: object = getattr(st, "st_reparse_tag", 0)
    return isinstance(reparse_tag, int) and reparse_tag in _DISALLOWED_REPARSE_TAGS


def _validate_regular_stat(st: os.stat_result, rel_label: str) -> None:
    if stat.S_ISLNK(st.st_mode) or _is_disallowed_reparse_stat(st):
        raise SafetyError(
            f"Symlink or junction refused: {rel_label}",
            fix="Replace symlinks or directory junctions with regular files.",
        )
    if not stat.S_ISREG(st.st_mode):
        raise SafetyError(
            f"Non-regular file refused: {rel_label}",
            fix="Replace with a regular file.",
        )
    if st.st_nlink > 1:
        raise SafetyError(
            f"Hardlink refused: {rel_label}",
            fix="Replace hardlinked files with independent regular files.",
        )


def _read_bytes_bounded(rel_label: str, target_path: Path) -> bytes:
    """Read a regular non-link file safely with a single fd and 2 MB cap."""
    try:
        lst = os.lstat(target_path)
    except OSError as exc:
        raise SafetyError(
            f"Cannot inspect metadata for {rel_label}: {exc}",
            fix="Verify file permissions and remove inaccessible links.",
        ) from exc
    _validate_regular_stat(lst, rel_label)

    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    try:
        fd = os.open(target_path, flags)
    except OSError as exc:
        raise SafetyError(
            f"Cannot open file {rel_label}: {exc}",
            fix="Verify file permissions and remove symlinks.",
        ) from exc

    try:
        st = os.fstat(fd)
        _validate_regular_stat(st, rel_label)
        l_ino = int(getattr(lst, "st_ino", 0))
        f_ino = int(getattr(st, "st_ino", 0))
        l_dev = int(getattr(lst, "st_dev", 0))
        f_dev = int(getattr(st, "st_dev", 0))
        if l_ino != 0 and f_ino != 0 and (l_dev, l_ino) != (f_dev, f_ino):
            raise SafetyError(
                f"File changed while opening (TOCTOU refused): {rel_label}",
                fix="Replace symlinks or avoid concurrent swaps during audit.",
            )
        if st.st_size > _MAX_FILE_BYTES:
            raise SafetyError(
                f"File exceeds {_MAX_FILE_BYTES}-byte limit: {rel_label}",
                fix="Keep audited files within 2 MB.",
            )
        chunks: list[bytes] = []
        total = 0
        while total <= _MAX_FILE_BYTES:
            chunk = os.read(fd, min(_READ_CHUNK_BYTES, _MAX_FILE_BYTES + 1 - total))
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
    finally:
        os.close(fd)

    if total > _MAX_FILE_BYTES:
        raise SafetyError(
            f"File exceeds {_MAX_FILE_BYTES}-byte limit: {rel_label}",
            fix="Keep audited files within 2 MB.",
        )
    return b"".join(chunks)


def _read_text_bounded(rel_label: str, target_path: Path) -> str:
    raw = _read_bytes_bounded(rel_label, target_path)
    if raw.startswith((codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE)):
        raise SafetyError(
            f"Unsupported UTF-32 BOM encoding in {rel_label}",
            fix="Re-save the file as UTF-8.",
        )
    if raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        raise SafetyError(
            f"Unsupported UTF-16 BOM encoding in {rel_label}",
            fix="Re-save the file as UTF-8.",
        )
    if raw.startswith(codecs.BOM_UTF8):
        raw = raw[len(codecs.BOM_UTF8) :]
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise SafetyError(
            f"Invalid UTF-8 content in {rel_label}: {exc}",
            fix="Re-save the file using valid UTF-8 encoding.",
        ) from exc


def _expand_leading_tabs(line: str) -> tuple[int, int]:
    """Return (visual_indent_col, raw_prefix_len) expanding leading tabs to 4-space stops."""
    col = 0
    idx = 0
    while idx < len(line):
        ch = line[idx]
        if ch == " ":
            col += 1
            idx += 1
        elif ch == "\t":
            col += 4 - (col % 4)
            idx += 1
        else:
            break
    return col, idx


def _is_escaped(text: str, index: int) -> bool:
    backslashes = 0
    pos = index - 1
    while pos >= 0 and text[pos] == "\\":
        backslashes += 1
        pos -= 1
    return backslashes % 2 == 1


def _find_closing_backticks(line: str, start: int, tick_len: int) -> int:
    pos = start
    length = len(line)
    while pos < length:
        if line[pos] != "`":
            pos += 1
            continue
        end = pos
        while end < length and line[end] == "`":
            end += 1
        if end - pos == tick_len:
            return pos
        pos = end
    return -1


def _strip_inline_code(line: str) -> str:
    """Replace inline code spans with spaces while preserving HTML comments."""
    if "`" not in line:
        return line
    out: list[str] = []
    pos = 0
    length = len(line)
    while pos < length:
        if line.startswith("<!--", pos):
            end_comment = line.find("-->", pos + 4)
            if end_comment == -1:
                out.append(line[pos:])
                break
            out.append(line[pos : end_comment + 3])
            pos = end_comment + 3
            continue
        if line[pos] != "`" or _is_escaped(line, pos):
            out.append(line[pos])
            pos += 1
            continue
        end = pos
        while end < length and line[end] == "`":
            end += 1
        tick_len = end - pos
        close = _find_closing_backticks(line, end, tick_len)
        if close == -1:
            out.append(line[pos:end])
            pos = end
        else:
            out.append(" " * (close + tick_len - pos))
            pos = close + tick_len
    return "".join(out)


def _strip_comments_on_line(line: str, in_comment: bool) -> tuple[str, bool]:
    """Replace HTML comment spans on a non-fenced line with spaces; keep inline code intact."""
    if not in_comment and "<!--" not in line:
        return line, False
    out: list[str] = []
    pos = 0
    length = len(line)
    while pos < length:
        if in_comment:
            end = line.find("-->", pos)
            if end == -1:
                out.append(" " * (length - pos))
                pos = length
            else:
                out.append(" " * (end + 3 - pos))
                pos = end + 3
                in_comment = False
            continue
        if line[pos] == "`" and not _is_escaped(line, pos):
            run_end = pos
            while run_end < length and line[run_end] == "`":
                run_end += 1
            tick_len = run_end - pos
            close = _find_closing_backticks(line, run_end, tick_len)
            if close == -1:
                out.append(line[pos:run_end])
                pos = run_end
            else:
                out.append(line[pos : close + tick_len])
                pos = close + tick_len
            continue
        if line.startswith("<!-->", pos):
            out.append("     ")
            pos += 5
            continue
        if line.startswith("<!--->", pos):
            out.append("      ")
            pos += 6
            continue
        if line.startswith("<!--", pos):
            end = line.find("-->", pos + 4)
            if end == -1:
                out.append(" " * (length - pos))
                pos = length
                in_comment = True
            else:
                out.append(" " * (end + 3 - pos))
                pos = end + 3
            continue
        out.append(line[pos])
        pos += 1
    return "".join(out), in_comment


def _strip_markdown(text: str, *, strip_inline: bool, strip_comments: bool) -> list[str]:
    """Strip fenced code blocks and optionally inline code or HTML comments."""
    cleaned: list[str] = []
    list_indents: list[int] = []
    fence_char: str | None = None
    fence_len = 0
    fence_indent = 0
    in_comment = False

    def _update_comment_state(raw_line: str) -> None:
        nonlocal in_comment
        pos = 0
        length = len(raw_line)
        while pos < length:
            if in_comment:
                end = raw_line.find("-->", pos)
                if end == -1:
                    return
                pos = end + 3
                in_comment = False
            else:
                start = raw_line.find("<!--", pos)
                if start == -1:
                    return
                end = raw_line.find("-->", start + 4)
                if end == -1:
                    in_comment = True
                    return
                pos = end + 3

    def _sanitize_line(raw_line: str) -> str:
        nonlocal in_comment
        if strip_comments:
            sanitized, in_comment = _strip_comments_on_line(raw_line, in_comment)
            return _strip_inline_code(sanitized) if strip_inline else sanitized
        _update_comment_state(raw_line)
        return _strip_inline_code(raw_line) if strip_inline else raw_line

    for line in re.split(r"\r\n|\r|\n", text):
        if fence_char is not None:
            leading_col, prefix_len = _expand_leading_tabs(line)
            if 0 <= leading_col <= max(fence_indent + 3, 3):
                tail = line[prefix_len:]
                run_len = len(tail) - len(tail.lstrip(fence_char))
                if run_len >= fence_len and tail[run_len:].strip() == "":
                    fence_char = None
                    fence_len = 0
                    fence_indent = 0
            cleaned.append("")
            continue

        if in_comment:
            cleaned.append(_sanitize_line(line))
            continue

        if line.strip() == "":
            cleaned.append("")
            continue

        leading_col, prefix_len = _expand_leading_tabs(line)
        list_match = _LIST_ITEM_RE.match(line)
        if list_match is not None:
            while list_indents and leading_col < list_indents[-1]:
                list_indents.pop()
            base_indent = list_indents[-1] if list_indents else 0
            if leading_col <= base_indent + 3:
                list_indents.append(len(list_match.group(0)))
            cleaned.append(_sanitize_line(line))
            continue

        while list_indents and leading_col < list_indents[-1]:
            list_indents.pop()
        base_indent = list_indents[-1] if list_indents else 0
        if leading_col <= base_indent + 3:
            fence_match = _FENCE_MARKER_RE.match(line[prefix_len:])
            if fence_match is not None:
                marker = fence_match.group(1)
                rest = line[prefix_len + fence_match.end() :]
                if marker[0] != "`" or "`" not in rest:
                    fence_char = marker[0]
                    fence_len = len(marker)
                    fence_indent = leading_col
                    cleaned.append("")
                    continue

        cleaned.append(_sanitize_line(line))

    return cleaned


def _is_safe_rel_posix_path(path_str: str) -> bool:
    if not path_str or _CONTROL_CHAR_RE.search(path_str) is not None:
        return False
    if "\\" in path_str or path_str.startswith("/") or path_str.endswith("/"):
        return False
    if len(path_str) >= 2 and path_str[0].isalpha() and path_str[1] == ":":
        return False
    if PurePosixPath(path_str).is_absolute():
        return False
    segments = path_str.split("/")
    if any(seg.lower() == ".git" for seg in segments):
        return False
    return all(seg not in {"", ".", ".."} for seg in segments)


def _parse_enforced_payload(payload: str) -> tuple[str, str] | None:
    if _CONTROL_CHAR_RE.search(payload) is not None:
        return None
    parts = payload.split("::")
    if len(parts) != 2:
        return None
    rel_target = parts[0].strip(" ")
    symbol = parts[1].strip(" ")
    if not _is_safe_rel_posix_path(rel_target):
        return None
    if _SYMBOL_RE.fullmatch(symbol) is None:
        return None
    return rel_target, symbol


def _is_potentially_redos_pattern(pattern_raw: str) -> bool:
    # Reject backreferences and nested quantifiers such as (a+)+ or (a*)* to prevent hangs.
    if re.search(r"\\[1-9]", pattern_raw) is not None:
        return True
    if re.search(r"\([^)]*[+*][^)]*\)\s*(?:[+*]|\{\d)", pattern_raw) is not None:
        return True
    return re.search(r"(?:[+*]|\})\s*[+*]", pattern_raw) is not None


def _parse_forbidden_payload(payload: str) -> tuple[str, str, re.Pattern[str]] | None:
    if _CONTROL_CHAR_RE.search(payload) is not None:
        return None
    sep_idx = payload.find("::")
    if sep_idx == -1:
        return None
    rel_target = payload[:sep_idx].strip(" ")
    pattern_raw = payload[sep_idx + 2 :].strip(" ")
    if not _is_safe_rel_posix_path(rel_target) or not pattern_raw:
        return None
    if _is_potentially_redos_pattern(pattern_raw):
        return None
    try:
        compiled = re.compile(pattern_raw)
    except re.error:
        return None
    return rel_target, pattern_raw, compiled


def _compile_symbol_patterns(symbol: str) -> tuple[re.Pattern[str], ...]:
    sym = re.escape(symbol)
    return (
        re.compile(rf"^{sym}[ \t]*(?::[^=\r\n]+)?=(?!=)", re.MULTILINE),
        re.compile(rf"^[ \t]*(?:async[ \t]+)?(?:def|class)[ \t]+{sym}\b", re.MULTILINE),
        re.compile(
            r"^[ \t]*(?:export[ \t]+)?(?:default[ \t]+)?(?:declare[ \t]+)?"
            r"(?:abstract[ \t]+)?(?:async[ \t]+)?"
            rf"(?:function[ \t]*\*?|class|const|let|var|interface|type|enum)[ \t]+{sym}\b",
            re.MULTILINE,
        ),
        re.compile(
            rf"^[ \t]*(?:func[ \t]+(?:\([^)\r\n]*\)[ \t]*)?|type[ \t]+|const[ \t]+|var[ \t]+)"
            rf"{sym}\b",
            re.MULTILINE,
        ),
        re.compile(
            r"^[ \t]*(?:pub(?:\([^)\r\n]*\))?[ \t]+)?(?:unsafe[ \t]+)?"
            r"(?:async[ \t]+)?(?:const[ \t]+)?"
            r"(?:extern[ \t]+(?:\"[^\"\r\n]*\"[ \t]+)?)?"
            rf"(?:fn|struct|enum|trait|type|const|static)[ \t]+{sym}\b",
            re.MULTILINE,
        ),
    )


def _symbol_exists(text: str, symbol: str, cache: dict[str, tuple[re.Pattern[str], ...]]) -> bool:
    patterns = cache.get(symbol)
    if patterns is None:
        patterns = _compile_symbol_patterns(symbol)
        cache[symbol] = patterns
    return any(pattern.search(text) is not None for pattern in patterns)


def _scan_spec_markers(cleaned_lines: list[str]) -> tuple[list[str], list[str]]:
    enforced: list[str] = []
    forbidden: list[str] = []
    for line in cleaned_lines:
        # Guard against O(N^2) backtracking on lines with repeated unclosed markers.
        if "<!--" not in line:
            continue
        last_close = line.rfind("-->")
        if last_close == -1:
            continue
        endpos = last_close + 3
        for match in _ENFORCED_MARKER_RE.finditer(line, 0, endpos):
            enforced.append(match.group(1))
        for match in _FORBIDDEN_MARKER_RE.finditer(line, 0, endpos):
            forbidden.append(match.group(1))
    return enforced, forbidden


def _walk_repo_files(safe_root: Path) -> list[str]:
    files: list[str] = []
    for current_root, dirnames, filenames in os.walk(safe_root, followlinks=False):
        current_path = Path(current_root)
        kept_dirs: list[str] = []
        for dirname in sorted(dirnames):
            if dirname.lower() == ".git":
                continue
            try:
                lst = os.lstat(current_path / dirname)
            except OSError:
                continue
            if stat.S_ISLNK(lst.st_mode) or _is_disallowed_reparse_stat(lst):
                continue
            kept_dirs.append(dirname)
        dirnames[:] = kept_dirs

        for filename in sorted(filenames):
            candidate = current_path / filename
            try:
                lst = os.lstat(candidate)
            except OSError:
                continue
            if (
                stat.S_ISLNK(lst.st_mode)
                or _is_disallowed_reparse_stat(lst)
                or not stat.S_ISREG(lst.st_mode)
            ):
                continue
            files.append(_to_rel_posix(safe_root, candidate))
    return sorted(files)


def _run_git_diff_names(safe_root: Path, rev_spec: str) -> list[str]:
    proc = run_git(safe_root, ["diff", "--name-only", "--no-renames", "-z", rev_spec, "--"])
    if proc.returncode != 0:
        detail = proc.stderr.strip() or f"exit code {proc.returncode}"
        raise GitError(
            f"Failed to inspect git diff '{rev_spec}': {detail}",
            fix="Verify repository health and --base reference, then retry.",
        )
    return [entry.replace("\\", "/") for entry in proc.stdout.split("\0") if entry]


def _collect_changed_files(safe_root: Path, base_ref: str) -> list[str]:
    if not is_git_repo(safe_root):
        raise GitError(
            "Target directory is not inside a git repository.",
            fix="Run inside a git repository or omit --base.",
        )
    validate_git_ref(safe_root, base_ref)
    cleaned_base = base_ref.strip()
    changed: set[str] = set()
    for rel in (
        *_run_git_diff_names(safe_root, f"{cleaned_base}..HEAD"),
        *_run_git_diff_names(safe_root, "HEAD"),
        *list_untracked_files(safe_root),
    ):
        if rel == STATE_DIR or rel.startswith(f"{STATE_DIR}/"):
            continue
        changed.add(rel)
    return sorted(changed)


def _load_target_text(
    safe_root: Path,
    rel_target: str,
    target_path: Path,
    cache: dict[str, str],
) -> str:
    _ = safe_root
    cached = cache.get(rel_target)
    if cached is not None:
        return cached
    text = _read_text_bounded(rel_target, target_path)
    cache[rel_target] = text
    return text


def _check_enforced_markers(
    safe_root: Path,
    spec_rel: str,
    payloads: list[str],
    target_text_cache: dict[str, str],
    symbol_pattern_cache: dict[str, tuple[re.Pattern[str], ...]],
    gaps: list[ConvergenceGap],
) -> None:
    for payload in payloads:
        parsed = _parse_enforced_payload(payload)
        if parsed is None:
            gaps.append(
                ConvergenceGap(
                    category="contradicts",
                    path=spec_rel,
                    marker="enforced",
                    message="Malformed or unsafe enforced marker",
                    fix="Use '<!-- enforced: <rel-posix-path>::<symbol> -->' with a safe path.",
                )
            )
            continue

        rel_target, symbol = parsed
        target_path = ensure_within_root(safe_root, Path(rel_target))
        if not target_path.exists() or not target_path.is_file():
            gaps.append(
                ConvergenceGap(
                    category="missing",
                    path=rel_target,
                    marker=f"{rel_target}::{symbol}",
                    message=f"Enforced target file not found: {_sanitize_ascii_line(rel_target)}",
                    fix="Implement the target file or update the enforced marker.",
                )
            )
            continue

        target_text = _load_target_text(safe_root, rel_target, target_path, target_text_cache)
        if not _symbol_exists(target_text, symbol, symbol_pattern_cache):
            gaps.append(
                ConvergenceGap(
                    category="partial",
                    path=rel_target,
                    marker=f"{rel_target}::{symbol}",
                    message=(
                        f"Symbol '{symbol}' not defined in {_sanitize_ascii_line(rel_target)}"
                    ),
                    fix="Implement the required symbol or update the enforced marker.",
                )
            )


def _check_forbidden_markers(
    safe_root: Path,
    spec_rel: str,
    payloads: list[str],
    target_text_cache: dict[str, str],
    gaps: list[ConvergenceGap],
) -> None:
    for payload in payloads:
        parsed = _parse_forbidden_payload(payload)
        if parsed is None:
            gaps.append(
                ConvergenceGap(
                    category="contradicts",
                    path=spec_rel,
                    marker="forbidden",
                    message="Malformed or unsafe forbidden marker",
                    fix="Use '<!-- forbidden: <rel-posix-path>::<regex> -->' with a safe path.",
                )
            )
            continue

        rel_target, pattern_raw, compiled = parsed
        target_path = ensure_within_root(safe_root, Path(rel_target))
        if not target_path.exists() or not target_path.is_file():
            continue

        target_text = _load_target_text(safe_root, rel_target, target_path, target_text_cache)
        if compiled.search(target_text) is not None:
            gaps.append(
                ConvergenceGap(
                    category="contradicts",
                    path=rel_target,
                    marker=f"{rel_target}::{pattern_raw}",
                    message=f"Forbidden pattern matched in {_sanitize_ascii_line(rel_target)}",
                    fix="Remove the forbidden construct or update the spec marker.",
                )
            )


def _check_plan_and_diff(
    safe_root: Path,
    plan_path: Path,
    base_ref: str | None,
    gaps: list[ConvergenceGap],
) -> None:
    safe_plan = ensure_within_root(safe_root, plan_path)
    if not safe_plan.exists() or not safe_plan.is_file():
        raise ConfigError(
            f"Plan file not found: {plan_path}",
            fix="Provide an existing plan.md file path inside the repository.",
        )

    plan_rel = _to_rel_posix(safe_root, safe_plan)
    plan_parts = plan_rel.split("/")
    if len(plan_parts) < 3 or plan_parts[0] != STATE_DIR or plan_parts[1] != _WORK_DIR:
        raise SafetyError(
            f"Plan file must sit strictly inside .vibe/work/: {plan_rel}",
            fix="Pass a plan.md path inside .vibe/work/.",
        )
    plan_text = _read_text_bounded(plan_rel, safe_plan)
    stripped_plan = "\n".join(
        _strip_markdown(plan_text, strip_inline=False, strip_comments=True)
    )
    _, owns = parse_plan_dag_headers(stripped_plan, work_id=plan_rel, plan_rel=plan_rel)

    repo_files: list[str] | None = None
    missing_test_owns = False
    src_owns_present: list[str] = []
    for pattern in owns:
        is_test_pat = (
            pattern.startswith("tests/")
            or "/tests/" in pattern
            or pattern.endswith("_test.py")
            or "/test_" in pattern
            or pattern.startswith("test_")
        )
        if pattern.startswith("src/"):
            src_owns_present.append(pattern)
        if any(ch in pattern for ch in _GLOB_CHARS):
            if repo_files is None:
                repo_files = (
                    list_repo_files(safe_root)
                    if is_git_repo(safe_root)
                    else _walk_repo_files(safe_root)
                )
            if not any(glob_matches_path(rel_file, pattern) for rel_file in repo_files):
                if is_test_pat:
                    missing_test_owns = True
                gaps.append(
                    ConvergenceGap(
                        category="missing",
                        path=pattern,
                        marker=None,
                        message=(
                            f"Declared plan Owns glob matches no files: "
                            f"{_sanitize_ascii_line(pattern)}"
                        ),
                        fix="Create matching file(s) or update the plan Owns header.",
                    )
                )
        else:
            target_path = ensure_within_root(safe_root, Path(pattern))
            if not target_path.exists() or not target_path.is_file():
                if is_test_pat:
                    missing_test_owns = True
                gaps.append(
                    ConvergenceGap(
                        category="missing",
                        path=pattern,
                        marker=None,
                        message=(
                            f"Declared plan Owns file not found: {_sanitize_ascii_line(pattern)}"
                        ),
                        fix="Create the file or update the plan Owns header.",
                    )
                )

    if missing_test_owns:
        for src_pat in src_owns_present:
            if any(ch in src_pat for ch in _GLOB_CHARS):
                continue
            src_path = ensure_within_root(safe_root, Path(src_pat))
            if src_path.exists() and src_path.is_file():
                gaps.append(
                    ConvergenceGap(
                        category="partial",
                        path=src_pat,
                        marker=None,
                        message=(
                            f"Declared code file lacks matching test Owns file: "
                            f"{_sanitize_ascii_line(src_pat)}"
                        ),
                        fix="Add the declared test file(s) matching this implementation.",
                    )
                )

    if base_ref is not None:
        for rel in _collect_changed_files(safe_root, base_ref):
            if not any(glob_matches_path(rel, pattern) for pattern in owns):
                gaps.append(
                    ConvergenceGap(
                        category="unrequested",
                        path=rel,
                        marker=None,
                        message=(
                            f"Changed file outside plan Owns: {_sanitize_ascii_line(rel)}"
                        ),
                        fix="Revert the out-of-scope change or update the plan Owns header.",
                    )
                )


def run_convergence_audit(
    repo_root: Path,
    spec_path: Path,
    *,
    plan_path: Path | None = None,
    base_ref: str | None = None,
) -> ConvergenceReport:
    """Audit repository files and symbols against spec markers, plan Owns, and git diff."""
    safe_root = ensure_within_root(repo_root, repo_root)
    safe_spec = ensure_within_root(safe_root, spec_path)
    if not safe_spec.exists() or not safe_spec.is_file():
        raise ConfigError(
            f"Spec file not found: {spec_path}",
            fix="Provide an existing Markdown spec file path inside the repository.",
        )

    spec_rel = _to_rel_posix(safe_root, safe_spec)
    spec_text = _read_text_bounded(spec_rel, safe_spec)
    cleaned_lines = _strip_markdown(spec_text, strip_inline=True, strip_comments=False)
    enforced_payloads, forbidden_payloads = _scan_spec_markers(cleaned_lines)

    gaps: list[ConvergenceGap] = []
    target_text_cache: dict[str, str] = {}
    symbol_pattern_cache: dict[str, tuple[re.Pattern[str], ...]] = {}

    _check_enforced_markers(
        safe_root,
        spec_rel,
        enforced_payloads,
        target_text_cache,
        symbol_pattern_cache,
        gaps,
    )
    _check_forbidden_markers(
        safe_root,
        spec_rel,
        forbidden_payloads,
        target_text_cache,
        gaps,
    )

    if plan_path is not None:
        _check_plan_and_diff(safe_root, plan_path, base_ref, gaps)
    elif base_ref is not None:
        if not is_git_repo(safe_root):
            raise GitError(
                "Target directory is not inside a git repository.",
                fix="Run inside a git repository or omit --base.",
            )
        validate_git_ref(safe_root, base_ref)

    gaps.sort(key=lambda gap: (gap.category, gap.path, gap.marker or "", gap.message))
    return ConvergenceReport(
        spec_rel=spec_rel,
        converged=not gaps,
        gaps=tuple(gaps),
    )


def _validate_append_target(safe_root: Path, append_to: Path) -> tuple[Path, str]:
    safe_target = ensure_within_root(safe_root, append_to)
    rel_posix = _to_rel_posix(safe_root, safe_target)
    rel_parts = rel_posix.split("/")
    if any(part.lower() == ".git" for part in rel_parts):
        raise SafetyError(
            f"Refusing to append under .git: {rel_posix}",
            fix="Choose a remediation report path strictly inside .vibe/work/.",
        )
    if len(rel_parts) < 3 or rel_parts[0] != STATE_DIR or rel_parts[1] != _WORK_DIR:
        raise SafetyError(
            f"Remediation report path must sit strictly inside .vibe/work/: {rel_posix}",
            fix="Pass an --append-to path inside .vibe/work/.",
        )
    if safe_target.exists() and safe_target.is_dir():
        raise SafetyError(
            f"Remediation report path is a directory: {rel_posix}",
            fix="Pass a regular file path inside .vibe/work/.",
        )
    return safe_target, rel_posix


def _atomic_write_bytes(safe_target: Path, rel_posix: str, payload: bytes) -> None:
    tmp_path: Path | None = None
    replaced = False
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=safe_target.parent,
            prefix=f".{safe_target.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            tmp_path = Path(handle.name)
            handle.write(payload)
            handle.flush()

        for attempt in range(5):
            try:
                os.replace(tmp_path, safe_target)
                replaced = True
                return
            except OSError as exc:
                retryable = isinstance(exc, PermissionError) or exc.errno in _RETRYABLE_ERRNOS
                if not retryable or attempt == 4:
                    raise SafetyError(
                        f"Atomic write failed for {rel_posix}: {exc}",
                        fix="Close processes locking the file and retry.",
                    ) from exc
                time.sleep(0.02 * (2**attempt))
    except SafetyError:
        raise
    except OSError as exc:
        raise SafetyError(
            f"Failed to write temporary file for {rel_posix}: {exc}",
            fix="Verify disk space and directory permissions.",
        ) from exc
    finally:
        if not replaced and tmp_path is not None:
            tmp_path.unlink(missing_ok=True)


def append_remediation_report(
    repo_root: Path,
    append_to: Path,
    report: ConvergenceReport,
) -> bool:
    """Append dated ASCII findings strictly under .vibe/work/; no-op when converged."""
    safe_root = ensure_within_root(repo_root, repo_root)
    safe_target, rel_posix = _validate_append_target(safe_root, append_to)
    if report.converged:
        return False
    existing_raw = (
        _read_bytes_bounded(rel_posix, safe_target) if os.path.lexists(safe_target) else b""
    )

    today = datetime.now(UTC).date().isoformat()
    lines = [f"## Convergence Audit Findings ({today})"]
    for gap in report.gaps:
        safe_path = _sanitize_ascii_line(gap.path)
        safe_msg = _sanitize_ascii_line(gap.message)
        lines.append(f"- [{gap.category}] {safe_path}: {safe_msg}")
    section_bytes = ("\n" + "\n".join(lines) + "\n").encode("ascii")

    try:
        safe_target.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise SafetyError(
            f"Cannot create parent directory for {rel_posix}: {exc}",
            fix="Verify directory permissions and path validity.",
        ) from exc

    _atomic_write_bytes(safe_target, rel_posix, existing_raw + section_bytes)
    return True
