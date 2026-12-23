"""Optional core gate validating standalone SKILL.md packs and mirror parity."""

from __future__ import annotations

import codecs
import hashlib
import os
import posixpath
import re
import stat
import time
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from urllib.parse import unquote

from vibe.core import (
    ConfigError,
    Finding,
    GateResult,
    SafetyError,
    VibeConfig,
    ensure_within_root,
)

_GATE_ID = "skill-lint"
_SKILL_ROOTS = ("skills", ".agents/skills")
_MAX_FILE_BYTES = 2 * 1024 * 1024
_MAX_SKILL_BYTES = 20_480
_EXTERNAL_SCHEMES = ("http://", "https://", "mailto:", "tel:", "data:")

_DISALLOWED_REPARSE_TAGS = frozenset({
    0xA0000003,  # IO_REPARSE_TAG_MOUNT_POINT (junction)
    0xA000000C,  # IO_REPARSE_TAG_SYMLINK
    0xA000001D,  # IO_REPARSE_TAG_LX_SYMLINK (WSL symlink)
})
_DISALLOWED_BOMS: tuple[tuple[bytes, str], ...] = (
    (codecs.BOM_UTF32_LE, "UTF-32 LE"),
    (codecs.BOM_UTF32_BE, "UTF-32 BE"),
    (codecs.BOM_UTF16_LE, "UTF-16 LE"),
    (codecs.BOM_UTF16_BE, "UTF-16 BE"),
)
_ALLOWED_FRONTMATTER_KEYS = frozenset({
    "name",
    "description",
    "license",
    "compatibility",
    "metadata",
    "allowed-tools",
})
_BLOCK_SCALAR_MARKERS = frozenset({"|", ">", "|-", ">-", "|+", ">+"})
_HOST_ENV_NAMES = (
    "CLAUDE_PROJECT_DIR",
    "CLAUDE_PLUGIN_ROOT",
    "CODEX_HOME",
    "GEMINI_CLI_HOME",
)

_SKILL_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_FM_KEY_RE = re.compile(r"^([A-Za-z0-9_-]+):(?:[ ]+(.*)|[ ]*)$")
_META_KEY_RE = re.compile(r"^([A-Za-z0-9][A-Za-z0-9_.-]*):(?:[ ]+(.*)|[ ]*)$")
_SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
_FENCE_MARKER_RE = re.compile(r"(`{3,}|~{3,})")
_MD_LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
_REF_DEF_RE = re.compile(r"^\s*\[[^\]]+\]:\s*(\S+)")
_HTML_HREF_RE = re.compile(r"""<a\b[^>]*\bhref\s*=\s*(?:"([^"]+)"|'([^']+)'|([^\s>]+))""", re.I)
_LINK_TITLE_RE = re.compile(r"""\s+(?:"[^"]*"|'[^']*')\s*$""")
_CANARY_RE = re.compile(r"<!--\s*canary:\s*([^\s>]+)\s*-->")
_HOST_ENV_RE = re.compile(
    r"\$\{(?:" + "|".join(_HOST_ENV_NAMES) + r")(?::[^}]*)?\}"
    r"|\$(?:env:)?" + r"(?:" + "|".join(_HOST_ENV_NAMES) + r")\b"
    r"|%(?:" + "|".join(_HOST_ENV_NAMES) + r")%",
    re.IGNORECASE,
)
_HIDDEN_UNICODE_RE = re.compile(
    r"[\x1b\u00ad\u034f\u115f\u1160\u180e\u200b-\u200f\u2028\u2029\u202a-\u202e"
    r"\u2060-\u2064\u2066-\u206f\u3164\ufeff"
    r"\U000e0000-\U000e007f\U000e0100-\U000e01ef]"
)
_DOWNLOAD_TOOL_RE = re.compile(r"\b(?:curl|wget)\b", re.IGNORECASE)
_PS_DOWNLOAD_RE = re.compile(
    r"\b(?:irm|iwr|invoke-restmethod|invoke-webrequest)\b",
    re.IGNORECASE,
)
_SHELL_SINK_RE = re.compile(
    r"^\s*(?:(?:sudo|env|command)\s+(?:-[A-Za-z0-9-]+\s+)*)*"
    r"(?:/[^\s]*/)?(?:sh|bash|zsh|dash|pwsh|powershell)\b",
    re.IGNORECASE,
)
_IEX_SINK_RE = re.compile(r"^\s*(?:iex|invoke-expression)\b", re.IGNORECASE)
_PROC_SUBST_RE = re.compile(
    r"\b(?:sh|bash|zsh|dash)\b[^|\n]*<\([^)]*\b(?:curl|wget)\b",
    re.IGNORECASE,
)
_IEX_CALL_RE = re.compile(
    r"\b(?:iex|invoke-expression)\b[^|\n]*\([^)]*\b(?:irm|iwr|invoke-restmethod|invoke-webrequest)\b",
    re.IGNORECASE,
)
_BYPASS_FLAG_RE = re.compile(
    r"(?:^|[\s`'\"(=])(?:--dangerously-[A-Za-z0-9-]+|--no-verify)(?=$|[\s`'\"=),;:.])",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class _SkillPack:
    root_rel: str
    name: str
    skill_rel: str
    skill_md_sha256: str
    canaries: tuple[str, ...]
    ref_hashes: dict[str, str]


def _elapsed_ms(started: float) -> int:
    return max(0, int((time.perf_counter() - started) * 1000))


def _is_disallowed_reparse_stat(st: os.stat_result) -> bool:
    reparse_tag: object = getattr(st, "st_reparse_tag", 0)
    return isinstance(reparse_tag, int) and reparse_tag in _DISALLOWED_REPARSE_TAGS


def _check_stat_no_link(st: os.stat_result, rel: str) -> None:
    if stat.S_ISLNK(st.st_mode) or _is_disallowed_reparse_stat(st):
        raise SafetyError(
            f"Symlink or junction refused: {rel}",
            fix="Replace symlinks or directory junctions with regular files or directories.",
        )


def _read_safe_bytes(safe_root: Path, rel: str) -> bytes:
    """Read a regular file safely via single file descriptor with TOCTOU and size guards."""
    target = ensure_within_root(safe_root, Path(rel))
    try:
        lst = os.lstat(target)
    except OSError as exc:
        raise SafetyError(
            f"Cannot inspect file metadata for {rel}: {exc}",
            fix="Verify file permissions and remove symlinks.",
        ) from exc
    _check_stat_no_link(lst, rel)
    if not stat.S_ISREG(lst.st_mode):
        raise SafetyError(
            f"Non-regular file refused: {rel}",
            fix="Replace with a regular file.",
        )
    if lst.st_nlink > 1:
        raise SafetyError(
            f"Hardlink refused: {rel}",
            fix="Replace hardlinked files with independent regular files.",
        )
    if lst.st_size > _MAX_FILE_BYTES:
        raise SafetyError(
            f"File exceeds {_MAX_FILE_BYTES}-byte limit: {rel}",
            fix="Keep skill pack files within 2 MB.",
        )

    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    try:
        fd = os.open(target, flags)
    except OSError as exc:
        raise SafetyError(
            f"Cannot open file {rel}: {exc}",
            fix="Ensure the path is a readable regular file without symlinks.",
        ) from exc
    try:
        st = os.fstat(fd)
        _check_stat_no_link(st, rel)
        if not stat.S_ISREG(st.st_mode):
            raise SafetyError(
                f"Non-regular file refused: {rel}",
                fix="Replace with a regular file.",
            )
        if st.st_nlink > 1:
            raise SafetyError(
                f"Hardlink refused: {rel}",
                fix="Replace hardlinked files with independent regular files.",
            )
        if (st.st_dev, st.st_ino) != (lst.st_dev, lst.st_ino):
            raise SafetyError(
                f"File changed during read: {rel}",
                fix="Retry after concurrent modifications stop.",
            )
        if st.st_size > _MAX_FILE_BYTES:
            raise SafetyError(
                f"File exceeds {_MAX_FILE_BYTES}-byte limit: {rel}",
                fix="Keep skill pack files within 2 MB.",
            )
        chunks: list[bytes] = []
        total = 0
        while total <= _MAX_FILE_BYTES:
            chunk = os.read(fd, min(65536, _MAX_FILE_BYTES + 1 - total))
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
    finally:
        os.close(fd)

    if total > _MAX_FILE_BYTES:
        raise SafetyError(
            f"File exceeds {_MAX_FILE_BYTES}-byte limit: {rel}",
            fix="Keep skill pack files within 2 MB.",
        )
    return b"".join(chunks)


def _decode_strict_utf8(raw: bytes, rel: str) -> str:
    for bom, label in _DISALLOWED_BOMS:
        if raw.startswith(bom):
            raise SafetyError(
                f"Unsupported {label} encoding in {rel}",
                fix="Re-save the file as UTF-8 without UTF-16/UTF-32 BOM.",
            )
    if b"\x00" in raw:
        raise SafetyError(
            f"Binary or NUL-byte content refused in {rel}",
            fix="Re-save the file as UTF-8 text without NUL bytes.",
        )
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise SafetyError(
            f"Invalid UTF-8 content in {rel}: {exc}",
            fix="Re-save the file using valid UTF-8 encoding.",
        ) from exc


def _discover_skill_dirs(safe_root: Path) -> list[tuple[str, str, str, Path]]:
    discovered: list[tuple[str, str, str, Path]] = []
    for root_rel in _SKILL_ROOTS:
        root_path = ensure_within_root(safe_root, Path(root_rel))
        try:
            root_stat = os.lstat(root_path)
        except FileNotFoundError:
            continue
        except OSError as exc:
            raise SafetyError(
                f"Cannot inspect directory {root_rel}: {exc}",
                fix="Check directory permissions and remove inaccessible links.",
            ) from exc
        _check_stat_no_link(root_stat, root_rel)
        if not stat.S_ISDIR(root_stat.st_mode):
            raise SafetyError(
                f"Skill root path is not a directory: {root_rel}",
                fix="Replace with a regular directory or remove it.",
            )

        try:
            entries = sorted(os.scandir(root_path), key=lambda entry: entry.name)
        except OSError as exc:
            raise SafetyError(
                f"Cannot list directory {root_rel}: {exc}",
                fix="Check directory permissions and retry.",
            ) from exc
        for entry in entries:
            entry_rel = f"{root_rel}/{entry.name}"
            entry_path = root_path / entry.name
            try:
                entry_stat = os.lstat(entry_path)
            except OSError as exc:
                raise SafetyError(
                    f"Cannot inspect entry {entry_rel}: {exc}",
                    fix="Check directory permissions and remove inaccessible links.",
                ) from exc
            _check_stat_no_link(entry_stat, entry_rel)
            if not stat.S_ISDIR(entry_stat.st_mode):
                continue
            ensure_within_root(safe_root, Path(entry_rel))

            skill_md_rel = f"{entry_rel}/SKILL.md"
            skill_md_path = entry_path / "SKILL.md"
            try:
                md_stat = os.lstat(skill_md_path)
            except FileNotFoundError:
                continue
            except OSError as exc:
                raise SafetyError(
                    f"Cannot inspect {skill_md_rel}: {exc}",
                    fix="Verify permissions and replace invalid links with regular files.",
                ) from exc
            _check_stat_no_link(md_stat, skill_md_rel)
            if not stat.S_ISREG(md_stat.st_mode):
                raise SafetyError(
                    f"Non-regular file refused: {skill_md_rel}",
                    fix="Replace SKILL.md with a regular file.",
                )
            discovered.append((root_rel, entry.name, entry_rel, entry_path))
    return discovered


def _walk_skill_files(safe_root: Path, skill_rel: str, skill_path: Path) -> list[str]:
    inner_files: list[str] = []
    for current_root, dirnames, filenames in os.walk(skill_path, followlinks=False):
        current_path = Path(current_root)
        dirnames.sort()
        filenames.sort()
        for dirname in dirnames:
            dir_path = current_path / dirname
            rel_posix = os.path.relpath(str(dir_path), str(safe_root)).replace("\\", "/")
            try:
                dst = os.lstat(dir_path)
            except OSError as exc:
                raise SafetyError(
                    f"Cannot inspect directory {rel_posix}: {exc}",
                    fix="Check permissions and remove inaccessible links.",
                ) from exc
            _check_stat_no_link(dst, rel_posix)
            ensure_within_root(safe_root, Path(rel_posix))
        for filename in filenames:
            file_path = current_path / filename
            rel_posix = os.path.relpath(str(file_path), str(safe_root)).replace("\\", "/")
            try:
                fst = os.lstat(file_path)
            except OSError as exc:
                raise SafetyError(
                    f"Cannot inspect file {rel_posix}: {exc}",
                    fix="Check permissions and remove inaccessible links.",
                ) from exc
            _check_stat_no_link(fst, rel_posix)
            if not stat.S_ISREG(fst.st_mode):
                raise SafetyError(
                    f"Non-regular file refused: {rel_posix}",
                    fix="Replace with a regular file.",
                )
            if fst.st_nlink > 1:
                raise SafetyError(
                    f"Hardlink refused: {rel_posix}",
                    fix="Replace hardlinked files with independent regular files.",
                )
            ensure_within_root(safe_root, Path(rel_posix))
            inner_rel = rel_posix[len(skill_rel) + 1 :]
            inner_files.append(inner_rel)
    return sorted(inner_files)


def _unquote_yaml_scalar(raw: str) -> str | None:
    if not raw:
        return ""
    if raw[0] in {"!", "&", "*", "{", "["} or raw in _BLOCK_SCALAR_MARKERS:
        return None
    if raw[0] == '"':
        out: list[str] = []
        idx = 1
        while idx < len(raw):
            ch = raw[idx]
            if ch == "\\" and idx + 1 < len(raw):
                nxt = raw[idx + 1]
                if nxt in {'"', "\\"}:
                    out.append(nxt)
                    idx += 2
                    continue
                return None
            if ch == '"':
                if idx != len(raw) - 1:
                    return None
                return "".join(out)
            out.append(ch)
            idx += 1
        return None
    if raw[0] == "'":
        out = []
        idx = 1
        while idx < len(raw):
            ch = raw[idx]
            if ch == "'":
                if idx + 1 < len(raw) and raw[idx + 1] == "'":
                    out.append("'")
                    idx += 2
                    continue
                if idx != len(raw) - 1:
                    return None
                return "".join(out)
            out.append(ch)
            idx += 1
        return None
    return raw


def _frontmatter_finding(rel: str, line: int | None, message: str) -> Finding:
    return Finding(
        path=rel,
        line=line,
        rule="skill-frontmatter-invalid",
        message=message,
        fix=(
            "Use a valid '---' YAML mapping with only allowlisted agentskills.io keys "
            "and matching 'name' and non-empty 'description'"
        ),
    )


def _check_frontmatter(
    skill_md_rel: str,
    skill_name: str,
    lines: list[str],
    findings: list[Finding],
) -> None:
    if not lines or lines[0] != "---":
        msg = (
            "SKILL.md must not start with a UTF-8 BOM before '---' frontmatter"
            if lines and lines[0].startswith("\ufeff")
            else "SKILL.md must begin with '---' frontmatter"
        )
        findings.append(_frontmatter_finding(skill_md_rel, 1, msg))
        return
    close_idx: int | None = None
    for idx in range(1, len(lines)):
        if lines[idx] == "---":
            close_idx = idx
            break
    if close_idx is None:
        findings.append(
            _frontmatter_finding(skill_md_rel, 1, "SKILL.md frontmatter is missing closing '---'")
        )
        return

    seen_keys: set[str] = set()
    values: dict[str, str] = {}
    key_lines: dict[str, int] = {}
    in_metadata = False
    metadata_indent: int | None = None
    metadata_keys: set[str] = set()

    for idx in range(1, close_idx):
        line_no = idx + 1
        raw_line = lines[idx]
        if "\t" in raw_line:
            findings.append(
                _frontmatter_finding(
                    skill_md_rel, line_no, "Tab characters are not allowed in frontmatter"
                )
            )
            continue
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        indent = len(raw_line) - len(raw_line.lstrip(" "))
        if indent > 0:
            if not in_metadata:
                findings.append(
                    _frontmatter_finding(
                        skill_md_rel,
                        line_no,
                        "Unexpected indented YAML line outside metadata mapping",
                    )
                )
                continue
            if metadata_indent is None:
                metadata_indent = indent
            elif indent != metadata_indent:
                findings.append(
                    _frontmatter_finding(
                        skill_md_rel,
                        line_no,
                        "Inconsistent indentation in metadata mapping",
                    )
                )
                continue
            meta_match = _META_KEY_RE.match(stripped)
            if meta_match is None:
                findings.append(
                    _frontmatter_finding(
                        skill_md_rel,
                        line_no,
                        "Invalid nested metadata entry; expected 'key: value'",
                    )
                )
                continue
            meta_key = meta_match.group(1)
            meta_raw = (meta_match.group(2) or "").strip()
            if meta_key in metadata_keys:
                findings.append(
                    _frontmatter_finding(
                        skill_md_rel,
                        line_no,
                        f"Duplicate metadata key '{meta_key}'",
                    )
                )
                continue
            metadata_keys.add(meta_key)
            meta_val = _unquote_yaml_scalar(meta_raw)
            if meta_val is None or meta_raw == "":
                findings.append(
                    _frontmatter_finding(
                        skill_md_rel,
                        line_no,
                        f"Metadata key '{meta_key}' must have a simple scalar value",
                    )
                )
            continue

        in_metadata = False
        metadata_indent = None
        match = _FM_KEY_RE.match(raw_line)
        if match is None:
            findings.append(
                _frontmatter_finding(
                    skill_md_rel,
                    line_no,
                    "Invalid frontmatter entry; expected top-level 'key: value' mapping",
                )
            )
            continue
        key = match.group(1)
        raw_val = (match.group(2) or "").strip()
        if key in seen_keys:
            findings.append(
                _frontmatter_finding(skill_md_rel, line_no, f"Duplicate frontmatter key '{key}'")
            )
            continue
        seen_keys.add(key)
        key_lines[key] = line_no
        if key not in _ALLOWED_FRONTMATTER_KEYS:
            findings.append(
                _frontmatter_finding(
                    skill_md_rel, line_no, f"Disallowed frontmatter key '{key}'"
                )
            )
            continue
        if key == "metadata":
            if raw_val != "":
                findings.append(
                    _frontmatter_finding(
                        skill_md_rel,
                        line_no,
                        "Frontmatter key 'metadata' must use nested key/value lines",
                    )
                )
            else:
                in_metadata = True
            values[key] = ""
            continue
        unquoted = _unquote_yaml_scalar(raw_val)
        if unquoted is None:
            findings.append(
                _frontmatter_finding(
                    skill_md_rel,
                    line_no,
                    f"Unsupported non-scalar YAML value for frontmatter key '{key}'",
                )
            )
            continue
        values[key] = unquoted

    name = values.get("name", "").strip()
    if not name:
        findings.append(
            _frontmatter_finding(
                skill_md_rel,
                key_lines.get("name", 1),
                "Frontmatter key 'name' is required and must be non-empty",
            )
        )
    elif _SKILL_SLUG_RE.fullmatch(name) is None or name != skill_name:
        findings.append(
            _frontmatter_finding(
                skill_md_rel,
                key_lines.get("name", 1),
                "Frontmatter 'name' must be a lowercase slug matching the parent directory",
            )
        )

    description = values.get("description", "").strip()
    if not description:
        findings.append(
            _frontmatter_finding(
                skill_md_rel,
                key_lines.get("description", 1),
                "Frontmatter key 'description' is required and must be non-empty",
            )
        )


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


def _strip_comments_on_line(line: str, in_comment: bool) -> tuple[str, bool]:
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
            end = pos
            while end < length and line[end] == "`":
                end += 1
            tick_len = end - pos
            close = _find_closing_backticks(line, end, tick_len)
            if close == -1:
                out.append(line[pos:end])
                pos = end
            else:
                out.append(line[pos : close + tick_len])
                pos = close + tick_len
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


def _strip_fenced_and_comments(lines: list[str]) -> list[str]:
    cleaned: list[str] = []
    fence_char: str | None = None
    fence_len = 0
    in_comment = False

    for line in lines:
        if fence_char is not None:
            stripped = line.lstrip(" ")
            indent = len(line) - len(stripped)
            if indent <= 3:
                run_len = len(stripped) - len(stripped.lstrip(fence_char))
                if run_len >= fence_len and stripped[run_len:].strip() == "":
                    fence_char = None
                    fence_len = 0
            cleaned.append("")
            continue

        if not in_comment:
            stripped = line.lstrip(" ")
            indent = len(line) - len(stripped)
            if indent <= 3:
                fence_match = _FENCE_MARKER_RE.match(stripped)
                if fence_match is not None:
                    marker = fence_match.group(1)
                    rest = stripped[fence_match.end() :]
                    if marker[0] != "`" or "`" not in rest:
                        fence_char = marker[0]
                        fence_len = len(marker)
                        cleaned.append("")
                        continue

        sanitized, in_comment = _strip_comments_on_line(line, in_comment)
        cleaned.append(sanitized)
    return cleaned


def _clean_link_target(raw_inside: str) -> str:
    stripped = raw_inside.strip()
    if stripped.startswith("<") and ">" in stripped:
        return stripped[1 : stripped.index(">")].strip()
    return _LINK_TITLE_RE.sub("", stripped).strip()


def _resolve_skill_link(inner_rel: str, raw_target: str) -> tuple[bool, str | None]:
    """Return (escaped, normalized_skill_rel_or_none) for a relative Markdown link."""
    cleaned = _clean_link_target(raw_target)
    if not cleaned or cleaned.lower().startswith(_EXTERNAL_SCHEMES):
        return False, None
    path_part, _, _ = cleaned.partition("#")
    path_part, _, _ = path_part.partition("?")
    if not path_part:
        return False, None
    decoded = unquote(path_part).replace("\\", "/")
    if (
        "\x00" in decoded
        or decoded.startswith("/")
        or PurePosixPath(decoded).is_absolute()
        or _SCHEME_RE.match(decoded) is not None
    ):
        return True, None
    base_dir = posixpath.dirname(inner_rel)
    joined = f"{base_dir}/{decoded}" if base_dir else decoded
    normalized = posixpath.normpath(joined)
    if normalized == ".." or normalized.startswith("../") or normalized.startswith("/"):
        return True, None
    return False, normalized


def _check_link_target(
    file_rel: str,
    inner_rel: str,
    line_no: int,
    raw_target: str,
    ref_lookup: dict[str, str],
    linked_refs: set[str] | None,
    findings: list[Finding],
) -> None:
    escaped, normalized = _resolve_skill_link(inner_rel, raw_target)
    if escaped:
        findings.append(
            Finding(
                path=file_rel,
                line=line_no,
                rule="skill-ref-escape",
                message="Markdown link escapes the skill root directory",
                fix="Use a relative path staying inside this skill directory",
            )
        )
        return
    if normalized is None or linked_refs is None:
        return
    norm_lower = normalized.lower()
    if norm_lower == "references" or norm_lower.startswith("references/"):
        canonical = ref_lookup.get(norm_lower)
        if canonical is None:
            findings.append(
                Finding(
                    path=file_rel,
                    line=line_no,
                    rule="skill-ref-unreachable",
                    message="Reference link target is missing or not a regular file",
                    fix="Update the link to target an existing regular file in references/",
                )
            )
        else:
            linked_refs.add(canonical)


def _scan_links(
    file_rel: str,
    inner_rel: str,
    lines: list[str],
    ref_lookup: dict[str, str],
    linked_refs: set[str] | None,
    findings: list[Finding],
) -> None:
    non_fenced = _strip_fenced_and_comments(lines)
    pending_target_line: int | None = None
    pending_buf: list[str] = []

    for line_no, line in enumerate(non_fenced, start=1):
        scannable = _strip_inline_code(line)
        if pending_target_line is not None:
            close_idx = scannable.find(")")
            if close_idx != -1:
                pending_buf.append(scannable[:close_idx])
                _check_link_target(
                    file_rel,
                    inner_rel,
                    pending_target_line,
                    " ".join(pending_buf),
                    ref_lookup,
                    linked_refs,
                    findings,
                )
                pending_target_line = None
                pending_buf = []
                scannable = scannable[close_idx + 1 :]
            else:
                pending_buf.append(scannable)
                continue

        for match in _MD_LINK_RE.finditer(scannable):
            _check_link_target(
                file_rel,
                inner_rel,
                line_no,
                match.group(1),
                ref_lookup,
                linked_refs,
                findings,
            )

        open_idx = scannable.rfind("](")
        if open_idx != -1 and ")" not in scannable[open_idx + 2 :]:
            pending_target_line = line_no
            pending_buf = [scannable[open_idx + 2 :]]

        ref_def = _REF_DEF_RE.match(scannable)
        if ref_def is not None:
            _check_link_target(
                file_rel,
                inner_rel,
                line_no,
                ref_def.group(1),
                ref_lookup,
                linked_refs,
                findings,
            )

        for href_match in _HTML_HREF_RE.finditer(scannable):
            href = href_match.group(1) or href_match.group(2) or href_match.group(3) or ""
            _check_link_target(
                file_rel,
                inner_rel,
                line_no,
                href,
                ref_lookup,
                linked_refs,
                findings,
            )


def _has_pipe_to_shell(line: str) -> bool:
    if _PROC_SUBST_RE.search(line) is not None or _IEX_CALL_RE.search(line) is not None:
        return True
    if "|" not in line:
        return False
    segments = line.split("|")
    saw_unix_dl = False
    saw_ps_dl = False
    for seg in segments:
        if saw_unix_dl and _SHELL_SINK_RE.match(seg) is not None:
            return True
        if saw_ps_dl and _IEX_SINK_RE.match(seg) is not None:
            return True
        if _DOWNLOAD_TOOL_RE.search(seg) is not None:
            saw_unix_dl = True
        if _PS_DOWNLOAD_RE.search(seg) is not None:
            saw_ps_dl = True
    return False


def _scan_content_safety(file_rel: str, lines: list[str], findings: list[Finding]) -> None:
    logical_lines: list[tuple[int, str]] = []
    buf_text = ""
    buf_line: int | None = None

    for line_no, line in enumerate(lines, start=1):
        if _HOST_ENV_RE.search(line) is not None:
            findings.append(
                Finding(
                    path=file_rel,
                    line=line_no,
                    rule="skill-host-env",
                    message="Host-specific environment variable detected",
                    fix="Use relative paths from the skill directory instead of host variables",
                )
            )
        if _HIDDEN_UNICODE_RE.search(line) is not None:
            findings.append(
                Finding(
                    path=file_rel,
                    line=line_no,
                    rule="skill-unsafe-command",
                    message="Hidden or bidirectional Unicode control character detected",
                    fix="Remove invisible or bidirectional Unicode control characters",
                )
            )
        if _BYPASS_FLAG_RE.search(line) is not None:
            findings.append(
                Finding(
                    path=file_rel,
                    line=line_no,
                    rule="skill-unsafe-command",
                    message="Unsafe verification or permission bypass flag detected",
                    fix="Remove bypass flags and keep checks and approvals enabled",
                )
            )
        stripped = line.rstrip()
        if stripped.endswith("\\"):
            part = stripped[:-1].rstrip()
            if buf_line is None:
                buf_line = line_no
                buf_text = part
            else:
                buf_text = f"{buf_text} {part}".strip()
            continue
        if buf_line is not None:
            logical_lines.append((buf_line, f"{buf_text} {stripped}".strip()))
            buf_line = None
            buf_text = ""
        else:
            logical_lines.append((line_no, line))

    if buf_line is not None and buf_text:
        logical_lines.append((buf_line, buf_text))

    for line_no, logical in logical_lines:
        if _has_pipe_to_shell(logical):
            findings.append(
                Finding(
                    path=file_rel,
                    line=line_no,
                    rule="skill-unsafe-command",
                    message="Pipe-to-shell command detected",
                    fix="Remove pipe-to-shell instructions and use pinned, auditable commands",
                )
            )


def _is_dev_test_file(inner_rel: str) -> bool:
    parts = inner_rel.split("/")
    if any(part.lower() == "tests" for part in parts[:-1]):
        return True
    name_lower = parts[-1].lower()
    return (name_lower.startswith("test-") and name_lower.endswith(".md")) or name_lower.endswith(
        "_test.md"
    )


def _is_hidden_ref(inner_rel: str) -> bool:
    sub_rel = inner_rel[len("references/") :]
    return any(part.startswith(".") for part in sub_rel.split("/"))


def _check_mirror_parity(packs: list[_SkillPack], findings: list[Finding]) -> None:
    by_name: dict[str, dict[str, _SkillPack]] = {}
    for pack in packs:
        by_name.setdefault(pack.name, {})[pack.root_rel] = pack

    for skill_name in sorted(by_name):
        roots = by_name[skill_name]
        if "skills" not in roots or ".agents/skills" not in roots:
            continue
        primary = roots["skills"]
        mirror = roots[".agents/skills"]
        mirror_md_rel = f"{mirror.skill_rel}/SKILL.md"
        if primary.skill_md_sha256 != mirror.skill_md_sha256:
            findings.append(
                Finding(
                    path=mirror_md_rel,
                    line=None,
                    rule="skill-mirror-parity",
                    message=(
                        f"Mirrored SKILL.md SHA-256 does not match {primary.skill_rel}/SKILL.md"
                    ),
                    fix=f"Sync {mirror_md_rel} with {primary.skill_rel}/SKILL.md",
                )
            )
        if primary.canaries != mirror.canaries:
            findings.append(
                Finding(
                    path=mirror_md_rel,
                    line=None,
                    rule="skill-mirror-parity",
                    message="Mirrored SKILL.md canary marker does not match primary copy",
                    fix=f"Align canary markers between {primary.skill_rel} and {mirror.skill_rel}",
                )
            )
        all_refs = sorted(set(primary.ref_hashes) | set(mirror.ref_hashes))
        for ref_rel in all_refs:
            p_hash = primary.ref_hashes.get(ref_rel)
            m_hash = mirror.ref_hashes.get(ref_rel)
            mirror_ref_rel = f"{mirror.skill_rel}/{ref_rel}"
            if p_hash is None:
                findings.append(
                    Finding(
                        path=mirror_ref_rel,
                        line=None,
                        rule="skill-mirror-parity",
                        message="Extra reference file exists only in mirrored skill pack",
                        fix=f"Remove extra file or sync {primary.skill_rel}/{ref_rel}",
                    )
                )
            elif m_hash is None:
                findings.append(
                    Finding(
                        path=mirror_ref_rel,
                        line=None,
                        rule="skill-mirror-parity",
                        message="Reference file is missing from mirrored skill pack",
                        fix=f"Copy {primary.skill_rel}/{ref_rel} into {mirror.skill_rel}/",
                    )
                )
            elif p_hash != m_hash:
                findings.append(
                    Finding(
                        path=mirror_ref_rel,
                        line=None,
                        rule="skill-mirror-parity",
                        message="Mirrored reference file SHA-256 does not match primary copy",
                        fix=f"Sync {mirror_ref_rel} with {primary.skill_rel}/{ref_rel}",
                    )
                )


def run_skill_lint(repo_root: Path, config: VibeConfig) -> GateResult:
    """Validate standalone SKILL.md packs under skills/ and .agents/skills/."""
    started = time.perf_counter()
    _ = config
    findings: list[Finding] = []
    packs: list[_SkillPack] = []
    try:
        safe_root = ensure_within_root(repo_root, repo_root)
        discovered = _discover_skill_dirs(safe_root)
        if not discovered:
            return GateResult(_GATE_ID, "skip", _elapsed_ms(started), ())

        for root_rel, skill_name, skill_rel, skill_path in discovered:
            inner_files = _walk_skill_files(safe_root, skill_rel, skill_path)
            for inner_rel in inner_files:
                if _is_dev_test_file(inner_rel):
                    findings.append(
                        Finding(
                            path=f"{skill_rel}/{inner_rel}",
                            line=None,
                            rule="skill-dev-test-file",
                            message="Development test file is not allowed inside a skill pack",
                            fix="Move test fixtures outside the skill directory",
                        )
                    )

            skill_md_rel = f"{skill_rel}/SKILL.md"
            skill_md_raw = _read_safe_bytes(safe_root, skill_md_rel)
            skill_md_text = _decode_strict_utf8(skill_md_raw, skill_md_rel)
            skill_md_sha = hashlib.sha256(skill_md_raw).hexdigest()
            skill_md_lines = skill_md_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
            canaries = tuple(_CANARY_RE.findall(skill_md_text))

            _check_frontmatter(skill_md_rel, skill_name, skill_md_lines, findings)
            if len(skill_md_raw) >= _MAX_SKILL_BYTES:
                findings.append(
                    Finding(
                        path=skill_md_rel,
                        line=None,
                        rule="skill-size-exceeded",
                        message=(
                            f"SKILL.md size ({len(skill_md_raw)} bytes) must be strictly "
                            f"less than {_MAX_SKILL_BYTES} bytes"
                        ),
                        fix="Move detailed guidance into references/ to stay under 20 KB",
                    )
                )

            ref_files = [rel for rel in inner_files if rel.lower().startswith("references/")]
            ref_lookup = {rel.lower(): rel for rel in ref_files}
            expected_md_refs = {
                rel
                for rel in ref_files
                if rel.lower().endswith(".md") and not _is_hidden_ref(rel)
            }
            ref_hashes: dict[str, str] = {}
            linked_refs: set[str] = set()

            _scan_links(
                skill_md_rel,
                "SKILL.md",
                skill_md_lines,
                ref_lookup,
                linked_refs,
                findings,
            )
            _scan_content_safety(skill_md_rel, skill_md_lines, findings)

            for ref_inner in ref_files:
                ref_repo_rel = f"{skill_rel}/{ref_inner}"
                ref_raw = _read_safe_bytes(safe_root, ref_repo_rel)
                ref_hashes[ref_inner] = hashlib.sha256(ref_raw).hexdigest()
                if ref_inner.lower().endswith(".md"):
                    ref_text = _decode_strict_utf8(ref_raw, ref_repo_rel)
                    ref_lines = ref_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
                    _scan_links(
                        ref_repo_rel, ref_inner, ref_lines, ref_lookup, None, findings
                    )
                    _scan_content_safety(ref_repo_rel, ref_lines, findings)

            for ref_inner in sorted(expected_md_refs):
                if ref_inner not in linked_refs:
                    findings.append(
                        Finding(
                            path=f"{skill_rel}/{ref_inner}",
                            line=None,
                            rule="skill-ref-unreachable",
                            message="Reference file is not linked directly from SKILL.md",
                            fix="Add a direct Markdown link to this file inside SKILL.md",
                        )
                    )

            packs.append(
                _SkillPack(
                    root_rel=root_rel,
                    name=skill_name,
                    skill_rel=skill_rel,
                    skill_md_sha256=skill_md_sha,
                    canaries=canaries,
                    ref_hashes=ref_hashes,
                )
            )

        _check_mirror_parity(packs, findings)
    except (SafetyError, ConfigError) as exc:
        return GateResult(
            _GATE_ID,
            "error",
            _elapsed_ms(started),
            (
                Finding(
                    path=None,
                    line=None,
                    rule="skill-lint-error",
                    message=exc.message,
                    fix=exc.fix,
                ),
            ),
        )

    findings.sort(key=lambda item: (item.path or "", item.line or 0, item.rule, item.message))
    status = "fail" if findings else "pass"
    return GateResult(_GATE_ID, status, _elapsed_ms(started), tuple(findings))
