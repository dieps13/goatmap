"""Conventional Commits validation gate for commit-msg hooks and manual checks."""

import codecs
import os
import re
import stat
import time
from pathlib import Path

from vibe.core import (
    ConfigError,
    Finding,
    GateResult,
    GitError,
    SafetyError,
    VibeConfig,
    ensure_within_root,
)

_DISALLOWED_BOMS = (
    codecs.BOM_UTF32_LE,
    codecs.BOM_UTF32_BE,
    codecs.BOM_UTF16_LE,
    codecs.BOM_UTF16_BE,
)

_GATE_ID = "commit-check"
_MAX_COMMIT_MSG_BYTES = 65536
_MAX_HEADER_LEN = 100
_COMMIT_TYPES = frozenset({
    "feat",
    "fix",
    "refactor",
    "perf",
    "style",
    "test",
    "docs",
    "build",
    "ops",
    "chore",
})
_ALLOWED_TYPES_TEXT = "feat, fix, refactor, perf, style, test, docs, build, ops, chore"
_DISALLOWED_REPARSE_TAGS = frozenset({
    0xA0000003,  # IO_REPARSE_TAG_MOUNT_POINT (junction)
    0xA000000C,  # IO_REPARSE_TAG_SYMLINK
    0xA000001D,  # IO_REPARSE_TAG_LX_SYMLINK (WSL symlink)
})

_SCISSORS_RE = re.compile(r"^#\s*-+\s*>8\s*-+\s*$")
_CONTROL_CHAR_RE = re.compile(r"[\x00-\x1f\x7f-\x9f]")
_HEADER_STRUCTURE_RE = re.compile(
    r"^(?P<type>[a-z]+)(?:\((?P<scope>[^()\s]+)\))?!?: (?P<desc>.+)$"
)


def _elapsed_ms(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)


def _is_contained(candidate: Path, base: Path) -> bool:
    try:
        candidate_norm = os.path.normcase(os.path.normpath(str(candidate)))
        base_norm = os.path.normcase(os.path.normpath(str(base)))
        return os.path.commonpath([base_norm, candidate_norm]) == base_norm
    except ValueError:
        return False


def _refuse_link(path: Path) -> None:
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return
    except OSError as exc:
        raise SafetyError(
            f"Cannot inspect path metadata for {path}: {exc}",
            fix="Check path permissions and retry.",
        ) from exc
    reparse_tag: object = getattr(st, "st_reparse_tag", 0)
    is_reparse = isinstance(reparse_tag, int) and reparse_tag in _DISALLOWED_REPARSE_TAGS
    if stat.S_ISLNK(st.st_mode) or is_reparse:
        raise SafetyError(
            f"Symlink or junction refused: {path}",
            fix="Replace symlinks or directory junctions with regular files or directories.",
        )


def _resolve_commit_msg_path(safe_root: Path, commit_msg_file: Path) -> Path:
    if not commit_msg_file.is_absolute():
        target = ensure_within_root(safe_root, commit_msg_file)
    elif _is_contained(commit_msg_file, safe_root):
        target = ensure_within_root(safe_root, commit_msg_file)
    else:
        # Allow external absolute paths so linked worktree COMMIT_EDITMSG files work.
        target = commit_msg_file
        _refuse_link(target)
        if target.parent != target:
            _refuse_link(target.parent)

    try:
        st = os.lstat(target)
    except OSError as exc:
        raise SafetyError(
            f"Cannot access commit message file {target}: {exc}",
            fix="Pass a readable regular file path to --commit-msg-file.",
        ) from exc

    reparse_tag: object = getattr(st, "st_reparse_tag", 0)
    is_reparse = isinstance(reparse_tag, int) and reparse_tag in _DISALLOWED_REPARSE_TAGS
    if stat.S_ISLNK(st.st_mode) or is_reparse:
        raise SafetyError(
            f"Symlink or junction refused: {target}",
            fix="Pass a regular file path without symlinks or junctions.",
        )
    if not stat.S_ISREG(st.st_mode):
        raise SafetyError(
            f"Commit message path is not a regular file: {target}",
            fix="Pass a regular file path to --commit-msg-file.",
        )
    if st.st_nlink > 1:
        raise SafetyError(
            f"Hardlink refused: {target}",
            fix="Replace the hardlinked commit message file with an independent regular file.",
        )
    if st.st_size > _MAX_COMMIT_MSG_BYTES:
        raise SafetyError(
            f"Commit message file exceeds {_MAX_COMMIT_MSG_BYTES}-byte limit: {target}",
            fix="Keep commit message files at or under 65536 bytes.",
        )
    return target


def _read_commit_msg_bounded(target: Path) -> str:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    try:
        fd = os.open(target, flags)
    except OSError as exc:
        raise SafetyError(
            f"Cannot access commit message file {target}: {exc}",
            fix="Pass a readable regular file path to --commit-msg-file.",
        ) from exc
    try:
        st = os.fstat(fd)
        reparse_tag: object = getattr(st, "st_reparse_tag", 0)
        is_reparse = isinstance(reparse_tag, int) and reparse_tag in _DISALLOWED_REPARSE_TAGS
        if stat.S_ISLNK(st.st_mode) or is_reparse:
            raise SafetyError(
                f"Symlink or junction refused: {target}",
                fix="Pass a regular file path without symlinks or junctions.",
            )
        if not stat.S_ISREG(st.st_mode):
            raise SafetyError(
                f"Commit message path is not a regular file: {target}",
                fix="Pass a regular file path to --commit-msg-file.",
            )
        if st.st_nlink > 1:
            raise SafetyError(
                f"Hardlink refused: {target}",
                fix="Replace the hardlinked commit message file with an independent regular file.",
            )
        if st.st_size > _MAX_COMMIT_MSG_BYTES:
            raise SafetyError(
                f"Commit message file exceeds {_MAX_COMMIT_MSG_BYTES}-byte limit: {target}",
                fix="Keep commit message files at or under 65536 bytes.",
            )
        chunks: list[bytes] = []
        total = 0
        while total <= _MAX_COMMIT_MSG_BYTES:
            chunk = os.read(fd, min(65536, _MAX_COMMIT_MSG_BYTES + 1 - total))
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
    finally:
        os.close(fd)
    if total > _MAX_COMMIT_MSG_BYTES:
        raise SafetyError(
            f"Commit message file exceeds {_MAX_COMMIT_MSG_BYTES}-byte limit: {target}",
            fix="Keep commit message files at or under 65536 bytes.",
        )
    raw = b"".join(chunks)
    if raw.startswith(_DISALLOWED_BOMS):
        raise SafetyError(
            f"Unsupported BOM encoding in commit message file: {target}",
            fix="Save the commit message file as UTF-8.",
        )
    if raw.startswith(codecs.BOM_UTF8):
        raw = raw[len(codecs.BOM_UTF8) :]
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise SafetyError(
            f"Commit message file is not valid UTF-8: {target}",
            fix="Save the commit message file as UTF-8.",
        ) from exc


def _strip_comments_and_scissors(text: str) -> list[tuple[int, str]]:
    normalized = text.replace("\r\n", "\n")
    kept: list[tuple[int, str]] = []
    for line_no, line in enumerate(normalized.split("\n"), 1):
        if _SCISSORS_RE.match(line):
            break
        if line.startswith("#"):
            continue
        kept.append((line_no, line))

    while kept and kept[0][1].strip() == "":
        kept.pop(0)
    while kept and kept[-1][1].strip() == "":
        kept.pop()
    return kept


def _validate_commit_lines(lines: list[tuple[int, str]], display_path: str) -> tuple[Finding, ...]:
    if not lines:
        return (
            Finding(
                path=display_path,
                line=None,
                rule="commit-empty",
                message="Commit message is empty after stripping comments",
                fix="Provide a Conventional Commits header line",
            ),
        )

    findings: list[Finding] = []
    for line_no, content in lines:
        if _CONTROL_CHAR_RE.search(content):
            findings.append(
                Finding(
                    path=display_path,
                    line=line_no,
                    rule="commit-control-char",
                    message="Commit message contains disallowed control character",
                    fix="Remove control characters from the commit message",
                )
            )

    header_line_no, header = lines[0]
    if header.startswith(("Merge ", 'Revert "')):
        return tuple(findings)

    if len(header) > _MAX_HEADER_LEN:
        findings.append(
            Finding(
                path=display_path,
                line=header_line_no,
                rule="commit-header-too-long",
                message=f"Commit header exceeds {_MAX_HEADER_LEN} characters",
                fix=f"Shorten the header line to {_MAX_HEADER_LEN} characters or fewer",
            )
        )

    match = _HEADER_STRUCTURE_RE.match(header)
    if match is None:
        findings.append(
            Finding(
                path=display_path,
                line=header_line_no,
                rule="commit-header-format",
                message="Commit header does not match Conventional Commits format",
                fix="Use '<type>(<optional-scope>)<!>: <description>'",
            )
        )
    else:
        commit_type = match.group("type")
        desc = match.group("desc")
        if commit_type not in _COMMIT_TYPES:
            findings.append(
                Finding(
                    path=display_path,
                    line=header_line_no,
                    rule="commit-type-invalid",
                    message="Commit type is not in the allowed Conventional Commits list",
                    fix=f"Use one of: {_ALLOWED_TYPES_TEXT}",
                )
            )
        first_char = desc[0]
        if not (first_char.isascii() and (first_char.islower() or first_char.isdigit())):
            findings.append(
                Finding(
                    path=display_path,
                    line=header_line_no,
                    rule="commit-header-format",
                    message="Commit description must start with an ASCII lowercase letter or digit",
                    fix="Start description with an ASCII lowercase letter or digit",
                )
            )
        if desc.rstrip().endswith("."):
            findings.append(
                Finding(
                    path=display_path,
                    line=header_line_no,
                    rule="commit-header-trailing-period",
                    message="Commit header description must not end with a period",
                    fix="Remove the trailing period from the header description",
                )
            )

    if len(lines) > 1 and lines[1][1].strip() != "":
        findings.append(
            Finding(
                path=display_path,
                line=lines[1][0],
                rule="commit-body-blank-line",
                message="Commit body must be separated from header by a blank line",
                fix="Insert a blank line between the header and the body",
            )
        )

    return tuple(findings)


def run_commit_check(
    repo_root: Path,
    config: VibeConfig,
    *,
    commit_msg_file: Path | None = None,
    required: bool = False,
) -> GateResult:
    """Validate a commit message file against Conventional Commits rules."""
    started = time.perf_counter()
    _ = config

    if commit_msg_file is None:
        if required:
            return GateResult(
                _GATE_ID,
                "error",
                _elapsed_ms(started),
                (
                    Finding(
                        path=None,
                        line=None,
                        rule="commit-check-error",
                        message="Missing --commit-msg-file for commit-check gate",
                        fix="Pass --commit-msg-file <path>",
                    ),
                ),
            )
        return GateResult(
            _GATE_ID,
            "skip",
            _elapsed_ms(started),
            (
                Finding(
                    path=None,
                    line=None,
                    rule="commit-msg-file-skipped",
                    message="No commit message file provided; skipping commit-check",
                    fix=None,
                ),
            ),
        )

    try:
        safe_root = ensure_within_root(repo_root, repo_root)
        target = _resolve_commit_msg_path(safe_root, commit_msg_file)
        text = _read_commit_msg_bounded(target)
        lines = _strip_comments_and_scissors(text)
        findings = _validate_commit_lines(lines, target.name)
    except (SafetyError, GitError, ConfigError) as exc:
        return GateResult(
            _GATE_ID,
            "error",
            _elapsed_ms(started),
            (
                Finding(
                    path=None,
                    line=None,
                    rule="commit-check-error",
                    message=exc.message,
                    fix=exc.fix,
                ),
            ),
        )

    status = "fail" if findings else "pass"
    return GateResult(_GATE_ID, status, _elapsed_ms(started), findings)
