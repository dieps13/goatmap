"""Optional core gate verifying spec enforcement markers against git and source symbols."""

from __future__ import annotations

import codecs
import os
import re
import stat
import time
from datetime import date
from pathlib import Path, PurePosixPath

from vibe.core import (
    ConfigError,
    Finding,
    GateResult,
    GitError,
    SafetyError,
    VibeConfig,
    ensure_within_root,
    is_git_repo,
    read_text_utf8,
    run_git,
)

_GATE_ID = "spec-freshness"
_FAIL_RULES = frozenset({"spec-orphaned", "spec-unknown", "spec-stale"})
_MAX_TARGET_BYTES = 2 * 1024 * 1024
_DISALLOWED_REPARSE_TAGS = frozenset({
    0xA0000003,
    0xA000000C,
    0xA000001D,
})

_FENCE_MARKER_RE = re.compile(r"(`{3,}|~{3,})")
_LIST_ITEM_RE = re.compile(r"^( *)((?:[-*+]|\d+[.)])\s+)")
_MARKER_RE = re.compile(r"<!--\s*enforced:(.*?)-->")
_SYMBOL_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_ISO_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_LAST_VERIFIED_RE = re.compile(
    r"^[ \t]*(?:[-*+][ \t]+)?(?:\*\*Last verified:\*\*|\*\*Last verified\*\*:|Last verified:)"
    r"[ \t]*(.*)$",
    re.IGNORECASE,
)


def _elapsed_ms(start: float) -> int:
    return int((time.monotonic() - start) * 1000)


def _normalize_dir(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = value.replace("\\", "/").strip("/")
    return normalized or None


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
    """Replace inline code spans with spaces while preserving HTML comments and line length."""
    if "`" not in line:
        return line
    out: list[str] = []
    pos = 0
    length = len(line)
    while pos < length:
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


def _strip_code_preserving_lines(text: str) -> list[str]:
    """Strip fenced code blocks and inline code spans while keeping HTML comments and lines."""
    cleaned: list[str] = []
    list_indents: list[int] = []
    fence_char: str | None = None
    fence_len = 0
    fence_indent = 0

    for line in text.splitlines():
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
            cleaned.append(_strip_inline_code(line))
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

        cleaned.append(_strip_inline_code(line))

    return cleaned


def _is_safe_rel_posix_path(path_str: str) -> bool:
    if not path_str:
        return False
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in path_str):
        return False
    if "\\" in path_str or path_str.startswith("/") or path_str.endswith("/"):
        return False
    if len(path_str) >= 2 and path_str[0].isalpha() and path_str[1] == ":":
        return False
    if PurePosixPath(path_str).is_absolute():
        return False
    segments = path_str.split("/")
    return all(seg not in {"", ".", ".."} for seg in segments)


def _parse_marker_payload(payload: str) -> tuple[str, str] | None:
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in payload):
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


def _parse_iso_date(token: str) -> date | None:
    if _ISO_DATE_RE.fullmatch(token) is None:
        return None
    try:
        return date.fromisoformat(token)
    except ValueError:
        return None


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


def _discover_markdown_docs(safe_root: Path, config: VibeConfig) -> list[tuple[str, Path]]:
    discovered: dict[str, Path] = {}
    for raw_dir in (config.paths.specs_dir, config.paths.decisions_dir):
        rel_dir = _normalize_dir(raw_dir)
        if rel_dir is None:
            continue
        dir_path = ensure_within_root(safe_root, Path(rel_dir))
        if not dir_path.exists() or not dir_path.is_dir():
            continue
        for current_root, dirnames, filenames in os.walk(dir_path, followlinks=False):
            current_path = Path(current_root)
            dirnames.sort()
            filenames.sort()
            for dirname in dirnames:
                ensure_within_root(safe_root, current_path / dirname)
            for filename in filenames:
                if filename.startswith("_") or not filename.lower().endswith(".md"):
                    continue
                candidate = ensure_within_root(safe_root, current_path / filename)
                if not candidate.is_file():
                    continue
                rel_posix = os.path.relpath(str(candidate), str(safe_root)).replace("\\", "/")
                discovered[rel_posix] = candidate
    return sorted(discovered.items())


def _is_shallow_repo(safe_root: Path) -> bool:
    proc = run_git(safe_root, ["rev-parse", "--is-shallow-repository"])
    if proc.returncode != 0:
        detail = proc.stderr.strip() or f"exit code {proc.returncode}"
        raise GitError(
            f"Failed to check shallow repository status: {detail}",
            fix="Verify git repository health and retry.",
        )
    return proc.stdout.strip().lower() == "true"


def _inspect_target_git_state(
    safe_root: Path,
    rel_target: str,
    *,
    is_shallow: bool,
) -> tuple[date | None, str | None]:
    """Return (commit_date, unverified_reason) for a clean tracked target file."""
    pathspec = f":(literal){rel_target}"
    ls_proc = run_git(safe_root, ["ls-files", "--error-unmatch", "--", pathspec])
    if ls_proc.returncode == 1:
        return None, "target file is untracked"
    if ls_proc.returncode != 0:
        detail = ls_proc.stderr.strip() or f"exit code {ls_proc.returncode}"
        raise GitError(
            f"Failed to check git tracking status for '{rel_target}': {detail}",
            fix="Verify git repository health and retry.",
        )

    st_proc = run_git(safe_root, ["status", "--porcelain", "--", pathspec])
    if st_proc.returncode != 0:
        detail = st_proc.stderr.strip() or f"exit code {st_proc.returncode}"
        raise GitError(
            f"Failed to check git working-tree status for '{rel_target}': {detail}",
            fix="Verify git repository health and retry.",
        )
    if st_proc.stdout.strip():
        return None, "target file has uncommitted changes"

    if is_shallow:
        return None, "repository is a shallow clone"

    log_proc = run_git(safe_root, ["log", "-1", "--format=%cs", "--", pathspec])
    if log_proc.returncode != 0:
        detail = log_proc.stderr.strip() or f"exit code {log_proc.returncode}"
        raise GitError(
            f"Failed to read git commit date for '{rel_target}': {detail}",
            fix="Verify git repository health and retry.",
        )
    commit_cs = log_proc.stdout.strip()
    if not commit_cs:
        return None, "target file has no commit timestamp"

    commit_date = _parse_iso_date(commit_cs)
    if commit_date is None:
        raise GitError(
            f"Unexpected git commit date format for '{rel_target}': {commit_cs}",
            fix="Verify git version and repository integrity.",
        )
    return commit_date, None


def _scan_doc_markers(
    lines: list[str],
) -> tuple[list[tuple[int, str]], list[tuple[int, str]]]:
    markers: list[tuple[int, str]] = []
    date_entries: list[tuple[int, str]] = []
    for line_no, line in enumerate(lines, start=1):
        for match in _MARKER_RE.finditer(line):
            markers.append((line_no, match.group(1)))
        date_match = _LAST_VERIFIED_RE.match(line)
        if date_match is not None:
            date_entries.append((line_no, date_match.group(1).strip()))
    return markers, date_entries


def _resolve_doc_verified_date(
    doc_rel: str,
    date_entries: list[tuple[int, str]],
    findings: list[Finding],
) -> tuple[date | None, bool]:
    # Keep the earliest valid date across duplicates so freshness checks stay conservative.
    verified_date: date | None = None
    has_invalid = False
    for line_no, raw_token in date_entries:
        parsed = _parse_iso_date(raw_token)
        if parsed is None:
            has_invalid = True
            findings.append(
                Finding(
                    path=doc_rel,
                    line=line_no,
                    rule="spec-unknown",
                    message="UNKNOWN: invalid Last verified date (expected YYYY-MM-DD)",
                    fix="Set 'Last verified:' to a valid calendar date in YYYY-MM-DD format.",
                )
            )
            continue
        if verified_date is None or parsed < verified_date:
            verified_date = parsed
    return verified_date, has_invalid


def _read_target_text_bounded(safe_root: Path, rel_target: str, target_path: Path) -> str:
    _ = safe_root
    try:
        lst = os.lstat(target_path)
    except OSError as exc:
        raise SafetyError(
            f"Cannot inspect target metadata for {rel_target}: {exc}",
            fix="Verify target file permissions and remove symlinks.",
        ) from exc
    lreparse_tag: object = getattr(lst, "st_reparse_tag", 0)
    if stat.S_ISLNK(lst.st_mode) or (
        isinstance(lreparse_tag, int) and lreparse_tag in _DISALLOWED_REPARSE_TAGS
    ):
        raise SafetyError(
            f"Symlink or junction refused: {rel_target}",
            fix="Replace symlinks or directory junctions with regular files.",
        )
    if not stat.S_ISREG(lst.st_mode):
        raise SafetyError(
            f"Non-regular target file refused: {rel_target}",
            fix="Replace with a regular file.",
        )
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    try:
        fd = os.open(target_path, flags)
    except OSError as exc:
        raise SafetyError(
            f"Cannot open target file {rel_target}: {exc}",
            fix="Verify target file permissions and remove symlinks.",
        ) from exc
    try:
        st = os.fstat(fd)
        reparse_tag: object = getattr(st, "st_reparse_tag", 0)
        is_reparse = isinstance(reparse_tag, int) and reparse_tag in _DISALLOWED_REPARSE_TAGS
        if stat.S_ISLNK(st.st_mode) or is_reparse:
            raise SafetyError(
                f"Symlink or junction refused: {rel_target}",
                fix="Replace symlinks or directory junctions with regular files.",
            )
        if not stat.S_ISREG(st.st_mode):
            raise SafetyError(
                f"Non-regular target file refused: {rel_target}",
                fix="Replace with a regular file.",
            )
        if st.st_nlink > 1:
            raise SafetyError(
                f"Hardlink refused: {rel_target}",
                fix="Replace hardlinked target files with independent regular files.",
            )
        if st.st_size > _MAX_TARGET_BYTES:
            raise SafetyError(
                f"Target file exceeds {_MAX_TARGET_BYTES}-byte limit: {rel_target}",
                fix="Keep spec-enforced target files within 2 MB.",
            )
        chunks: list[bytes] = []
        total = 0
        while total <= _MAX_TARGET_BYTES:
            chunk = os.read(fd, min(65536, _MAX_TARGET_BYTES + 1 - total))
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
    finally:
        os.close(fd)
    if total > _MAX_TARGET_BYTES:
        raise SafetyError(
            f"Target file exceeds {_MAX_TARGET_BYTES}-byte limit: {rel_target}",
            fix="Keep spec-enforced target files within 2 MB.",
        )
    raw = b"".join(chunks)
    if raw.startswith((codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE)):
        raise SafetyError(
            f"Unsupported UTF-32 BOM encoding in target file: {rel_target}",
            fix="Re-save the target file as UTF-8.",
        )
    if raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        raise SafetyError(
            f"Unsupported UTF-16 BOM encoding in target file: {rel_target}",
            fix="Re-save the target file as UTF-8.",
        )
    if raw.startswith(codecs.BOM_UTF8):
        raw = raw[len(codecs.BOM_UTF8) :]
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise SafetyError(
            f"Target file is not valid UTF-8: {rel_target}",
            fix="Re-save the target file as UTF-8.",
        ) from exc


def _evaluate_doc(
    *,
    safe_root: Path,
    doc_rel: str,
    doc_path: Path,
    is_shallow: bool,
    target_text_cache: dict[str, str],
    git_state_cache: dict[str, tuple[date | None, str | None]],
    symbol_pattern_cache: dict[str, tuple[re.Pattern[str], ...]],
    findings: list[Finding],
) -> None:
    text = read_text_utf8(doc_path, root=safe_root, allow_bom=True, refuse_hardlink=True)
    cleaned_lines = _strip_code_preserving_lines(text)
    markers, date_entries = _scan_doc_markers(cleaned_lines)
    if not markers:
        return

    verified_date, has_invalid_date = _resolve_doc_verified_date(doc_rel, date_entries, findings)

    for line_no, payload in markers:
        parsed_marker = _parse_marker_payload(payload)
        if parsed_marker is None:
            findings.append(
                Finding(
                    path=doc_rel,
                    line=line_no,
                    rule="spec-unknown",
                    message="UNKNOWN: malformed or unsafe enforced marker",
                    fix="Use '<!-- enforced: <rel-posix-path>::<symbol> -->' with a safe path.",
                )
            )
            continue

        rel_target, symbol = parsed_marker
        target_path = ensure_within_root(safe_root, Path(rel_target))
        if not target_path.exists() or not target_path.is_file():
            findings.append(
                Finding(
                    path=doc_rel,
                    line=line_no,
                    rule="spec-orphaned",
                    message=f"ORPHANED: target file not found ({rel_target}::{symbol})",
                    fix="Update or remove the enforced marker to point to an existing file.",
                )
            )
            continue

        target_text = target_text_cache.get(rel_target)
        if target_text is None:
            target_text = _read_target_text_bounded(safe_root, rel_target, target_path)
            target_text_cache[rel_target] = target_text

        if not _symbol_exists(target_text, symbol, symbol_pattern_cache):
            findings.append(
                Finding(
                    path=doc_rel,
                    line=line_no,
                    rule="spec-orphaned",
                    message=f"ORPHANED: symbol '{symbol}' not found in {rel_target}",
                    fix="Update or remove the enforced marker to match an existing symbol.",
                )
            )
            continue

        if has_invalid_date:
            continue

        if verified_date is None:
            findings.append(
                Finding(
                    path=doc_rel,
                    line=line_no,
                    rule="spec-unverified",
                    message=f"UNVERIFIED: {rel_target}::{symbol} (missing Last verified date)",
                    fix="Add 'Last verified: YYYY-MM-DD' to the document.",
                )
            )
            continue

        git_state = git_state_cache.get(rel_target)
        if git_state is None:
            git_state = _inspect_target_git_state(safe_root, rel_target, is_shallow=is_shallow)
            git_state_cache[rel_target] = git_state
        commit_date, unverified_reason = git_state

        if unverified_reason is not None or commit_date is None:
            reason = unverified_reason or "target commit date unavailable"
            findings.append(
                Finding(
                    path=doc_rel,
                    line=line_no,
                    rule="spec-unverified",
                    message=f"UNVERIFIED: {rel_target}::{symbol} ({reason})",
                    fix="Verify against a full clone with clean committed target files.",
                )
            )
            continue

        if commit_date > verified_date:
            findings.append(
                Finding(
                    path=doc_rel,
                    line=line_no,
                    rule="spec-stale",
                    message=(
                        f"STALE: {rel_target}::{symbol} "
                        f"(commit {commit_date.isoformat()} > verified {verified_date.isoformat()})"
                    ),
                    fix=f"Re-verify {rel_target}::{symbol} and update 'Last verified:'.",
                )
            )
            continue

        findings.append(
            Finding(
                path=doc_rel,
                line=line_no,
                rule="spec-fresh",
                message=(
                    f"FRESH: {rel_target}::{symbol} "
                    f"(verified {verified_date.isoformat()}, commit {commit_date.isoformat()})"
                ),
                fix=None,
            )
        )


def run_spec_freshness(repo_root: Path, config: VibeConfig) -> GateResult:
    """Validate enforced spec/ADR markers against source symbols and git commit dates."""
    start = time.monotonic()
    try:
        safe_root = ensure_within_root(repo_root, repo_root)
        if not is_git_repo(safe_root):
            raise GitError(
                "Target directory is not inside a git repository.",
                fix="Run inside a git repository or initialize with 'git init'.",
            )

        is_shallow = _is_shallow_repo(safe_root)
        docs = _discover_markdown_docs(safe_root, config)
        findings: list[Finding] = []
        target_text_cache: dict[str, str] = {}
        git_state_cache: dict[str, tuple[date | None, str | None]] = {}
        symbol_pattern_cache: dict[str, tuple[re.Pattern[str], ...]] = {}

        for doc_rel, doc_path in docs:
            _evaluate_doc(
                safe_root=safe_root,
                doc_rel=doc_rel,
                doc_path=doc_path,
                is_shallow=is_shallow,
                target_text_cache=target_text_cache,
                git_state_cache=git_state_cache,
                symbol_pattern_cache=symbol_pattern_cache,
                findings=findings,
            )
    except (GitError, SafetyError, ConfigError) as exc:
        return GateResult(
            id=_GATE_ID,
            status="error",
            duration_ms=_elapsed_ms(start),
            findings=(
                Finding(
                    path=None,
                    line=None,
                    rule="spec-freshness-error",
                    message=exc.message,
                    fix=exc.fix,
                ),
            ),
        )

    findings.sort(key=lambda item: (item.path or "", item.line or 0, item.rule, item.message))
    if any(item.rule in _FAIL_RULES for item in findings):
        status = "fail"
    elif any(item.rule == "spec-unverified" for item in findings):
        status = "skip"
    else:
        status = "pass"

    return GateResult(
        id=_GATE_ID,
        status=status,
        duration_ms=_elapsed_ms(start),
        findings=tuple(findings),
    )
