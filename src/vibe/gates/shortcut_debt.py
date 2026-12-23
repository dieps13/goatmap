"""Debt-tracking gate enforcing ceiling and upgrade triggers on shortcut comments."""

import codecs
import os
import re
import stat
import time
from pathlib import Path, PurePosixPath

from vibe.core import (
    ConfigError,
    Finding,
    GateResult,
    GitError,
    SafetyError,
    VibeConfig,
    ensure_within_root,
    list_repo_files,
)

_GATE_ID = "shortcut-debt"
_BINARY_PROBE_BYTES = 8192
_MAX_FILE_BYTES = 2 * 1024 * 1024
_PROSE_SUFFIXES = frozenset({".md", ".txt", ".rst"})
_DISALLOWED_BOMS = (
    codecs.BOM_UTF32_LE,
    codecs.BOM_UTF32_BE,
    codecs.BOM_UTF16_LE,
    codecs.BOM_UTF16_BE,
)
_DISALLOWED_REPARSE_TAGS = frozenset({
    0xA0000003,  # IO_REPARSE_TAG_MOUNT_POINT (junction)
    0xA000000C,  # IO_REPARSE_TAG_SYMLINK
    0xA000001D,  # IO_REPARSE_TAG_LX_SYMLINK (WSL symlink)
})

_SHORTCUT_MARKER_RE = re.compile(r"\bshortcut:(?P<payload>.*)$", re.IGNORECASE)


def _elapsed_ms(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)


def _is_skipped_path(rel: str) -> bool:
    if rel.split("/", 1)[0] == ".vibe":
        return True
    return PurePosixPath(rel).suffix.lower() in _PROSE_SUFFIXES


def _probe_and_read(safe_root: Path, rel: str) -> str | None:
    target = ensure_within_root(safe_root, Path(rel))
    try:
        lst = os.lstat(target)
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise SafetyError(
            f"Cannot inspect file metadata for {rel}: {exc}",
            fix="Check file permissions and retry.",
        ) from exc
    lreparse_tag: object = getattr(lst, "st_reparse_tag", 0)
    if stat.S_ISLNK(lst.st_mode) or (
        isinstance(lreparse_tag, int) and lreparse_tag in _DISALLOWED_REPARSE_TAGS
    ):
        raise SafetyError(
            f"Symlink or junction refused: {rel}",
            fix="Replace symlinks or directory junctions with regular files.",
        )
    if not stat.S_ISREG(lst.st_mode):
        raise SafetyError(
            f"Non-regular file refused: {rel}",
            fix="Remove special files or symlinks from the repository.",
        )
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    try:
        fd = os.open(target, flags)
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise SafetyError(
            f"Cannot open file {rel}: {exc}",
            fix="Check file permissions and remove symlinks.",
        ) from exc
    try:
        st = os.fstat(fd)
        reparse_tag: object = getattr(st, "st_reparse_tag", 0)
        is_reparse = isinstance(reparse_tag, int) and reparse_tag in _DISALLOWED_REPARSE_TAGS
        if stat.S_ISLNK(st.st_mode) or is_reparse:
            raise SafetyError(
                f"Symlink or junction refused: {rel}",
                fix="Replace symlinks or directory junctions with regular files.",
            )
        if not stat.S_ISREG(st.st_mode):
            raise SafetyError(
                f"Non-regular file refused: {rel}",
                fix="Remove special files or symlinks from the repository.",
            )
        if st.st_nlink > 1:
            raise SafetyError(
                f"Hardlink refused: {rel}",
                fix="Replace hardlinked files with independent regular files.",
            )
        if st.st_size > _MAX_FILE_BYTES:
            return None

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
        return None

    raw = b"".join(chunks)
    probe = raw[:_BINARY_PROBE_BYTES]
    if raw.startswith(_DISALLOWED_BOMS):
        raise SafetyError(
            f"Unsupported BOM encoding in {rel}.",
            fix="Re-save the file as UTF-8.",
        )
    if b"\x00" in probe:
        return None
    if raw.startswith(codecs.BOM_UTF8):
        raw = raw[len(codecs.BOM_UTF8) :]
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise SafetyError(
            f"File is not valid UTF-8: {rel}",
            fix="Re-save the file as UTF-8.",
        ) from exc


def _has_valid_shortcut_payload(payload: str) -> bool:
    if "," not in payload:
        return False
    limit, trigger = payload.split(",", 1)
    return bool(limit.strip() and trigger.strip())


def _extract_comment_spans(line: str, *, in_block: bool) -> tuple[list[str], bool]:
    """Extract all comment text spans on a line while skipping string literals."""
    spans: list[str] = []
    n = len(line)
    idx = 0
    quote: str | None = None

    while idx < n:
        if in_block:
            close_idx = line.find("*/", idx)
            if close_idx == -1:
                spans.append(line[idx:])
                return spans, True
            spans.append(line[idx:close_idx])
            idx = close_idx + 2
            in_block = False
            continue

        ch = line[idx]
        if quote is not None:
            if ch == "\\" and idx + 1 < n:
                idx += 2
                continue
            if ch == quote:
                quote = None
            idx += 1
            continue

        if ch in {'"', "'"}:
            quote = ch
            idx += 1
            continue
        if ch == "#":
            spans.append(line[idx + 1 :])
            return spans, False
        if ch == "/" and idx + 1 < n:
            nxt = line[idx + 1]
            if nxt == "/":
                if idx == 0 or line[idx - 1] != ":":
                    spans.append(line[idx + 2 :])
                    return spans, False
                idx += 2
                continue
            if nxt == "*":
                in_block = True
                idx += 2
                continue
        if (
            ch == "-"
            and idx + 1 < n
            and line[idx + 1] == "-"
            and (idx == 0 or line[idx - 1].isspace())
        ):
            spans.append(line[idx + 2 :])
            return spans, False
        idx += 1

    return spans, in_block


def _scan_lines(rel: str, text: str) -> list[Finding]:
    findings: list[Finding] = []
    in_block = False
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    for line_no, line in enumerate(normalized.split("\n"), 1):
        spans, in_block = _extract_comment_spans(line, in_block=in_block)
        flagged_line = False
        for comment_text in spans:
            shortcut_match = _SHORTCUT_MARKER_RE.search(comment_text)
            if shortcut_match is None:
                continue
            if not _has_valid_shortcut_payload(shortcut_match.group("payload")):
                flagged_line = True
                break
        if flagged_line:
            findings.append(
                Finding(
                    path=rel,
                    line=line_no,
                    rule="shortcut-no-trigger",
                    message="Shortcut comment missing ceiling or upgrade trigger",
                    fix="Use 'shortcut: <limit>, <when to upgrade>'",
                )
            )
    return findings


def run_shortcut_debt(repo_root: Path, config: VibeConfig) -> GateResult:
    """Scan repository source files for shortcut comments missing ceiling or upgrade trigger."""
    started = time.perf_counter()
    _ = config
    findings: list[Finding] = []
    try:
        safe_root = ensure_within_root(repo_root, repo_root)
        for rel in list_repo_files(safe_root):
            if _is_skipped_path(rel):
                continue
            text = _probe_and_read(safe_root, rel)
            if text is None:
                continue
            findings.extend(_scan_lines(rel, text))
    except (GitError, SafetyError, ConfigError) as exc:
        return GateResult(
            _GATE_ID,
            "error",
            _elapsed_ms(started),
            (
                Finding(
                    path=None,
                    line=None,
                    rule="shortcut-debt-error",
                    message=exc.message,
                    fix=exc.fix,
                ),
            ),
        )

    status = "fail" if findings else "pass"
    return GateResult(_GATE_ID, status, _elapsed_ms(started), tuple(findings))
