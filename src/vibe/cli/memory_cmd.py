"""CLI command handlers for `vibe memory`."""

import codecs
import os
import re
import stat
import time
from pathlib import Path
from typing import cast

from vibe.core import (
    DEFAULT_RECALL_TOKEN_BUDGET,
    ConfigError,
    ExitCode,
    Finding,
    GateResult,
    MemoryScope,
    SafetyError,
    add_memory,
    doctor_memory,
    ensure_within_root,
    format_memory_recall,
    memory_history,
    recall_memory,
    supersede_memory,
)

_MAX_ENTRY_BYTES = 4096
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
_FENCE_MARKER_RE = re.compile(r"<<<((?:END_)?VIBE_MEMORY:)")


def _elapsed_ms(started_at: float) -> int:
    return max(0, int((time.perf_counter() - started_at) * 1000))


def _sanitize_fence_text(text: str) -> str:
    return _FENCE_MARKER_RE.sub(r"< < <\1", text)


def _validate_regular_stat(st: os.stat_result, file_label: Path) -> None:
    reparse_tag: object = getattr(st, "st_reparse_tag", 0)
    if stat.S_ISLNK(st.st_mode) or (
        isinstance(reparse_tag, int) and reparse_tag in _DISALLOWED_REPARSE_TAGS
    ):
        raise SafetyError(
            f"Symlink or junction refused: {file_label}",
            fix="Pass a regular file inside the repository.",
        )
    if not stat.S_ISREG(st.st_mode):
        raise SafetyError(
            f"Non-regular file refused: {file_label}",
            fix="Pass a regular file inside the repository.",
        )
    if st.st_nlink > 1:
        raise SafetyError(
            f"Hardlink refused: {file_label}",
            fix="Replace hardlinked files with independent regular files.",
        )


def _read_entry_file_bounded(safe_root: Path, file_path: Path) -> str:
    safe_file = ensure_within_root(safe_root, file_path)
    try:
        lst = os.lstat(safe_file)
    except FileNotFoundError as exc:
        raise ConfigError(
            f"Input file not found: {file_path}",
            fix="Pass an existing UTF-8 file inside the repository.",
        ) from exc
    except OSError as exc:
        raise SafetyError(
            f"Cannot inspect input file {file_path}: {exc}",
            fix="Verify file permissions and remove inaccessible links.",
        ) from exc
    _validate_regular_stat(lst, file_path)

    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    try:
        fd = os.open(safe_file, flags)
    except FileNotFoundError as exc:
        raise ConfigError(
            f"Input file not found: {file_path}",
            fix="Pass an existing UTF-8 file inside the repository.",
        ) from exc
    except OSError as exc:
        raise SafetyError(
            f"Cannot open input file {file_path}: {exc}",
            fix="Verify file permissions and remove symlinks.",
        ) from exc

    max_read = _MAX_ENTRY_BYTES + 1
    try:
        st = os.fstat(fd)
        _validate_regular_stat(st, file_path)
        l_ino = int(getattr(lst, "st_ino", 0))
        f_ino = int(getattr(st, "st_ino", 0))
        l_dev = int(getattr(lst, "st_dev", 0))
        f_dev = int(getattr(st, "st_dev", 0))
        if l_ino != 0 and f_ino != 0 and (l_dev, l_ino) != (f_dev, f_ino):
            raise SafetyError(
                f"File changed while opening (TOCTOU refused): {file_path}",
                fix="Avoid concurrent swaps and retry.",
            )
        if st.st_size > _MAX_ENTRY_BYTES:
            raise ConfigError(
                f"Memory entry exceeds {_MAX_ENTRY_BYTES} UTF-8 bytes.",
                fix=f"Shorten content so total entry size is at most {_MAX_ENTRY_BYTES} bytes.",
                exit_code=ExitCode.FAIL,
            )
        chunks: list[bytes] = []
        total = 0
        while total < max_read:
            chunk = os.read(fd, max_read - total)
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
    finally:
        os.close(fd)

    if total > _MAX_ENTRY_BYTES:
        raise ConfigError(
            f"Memory entry exceeds {_MAX_ENTRY_BYTES} UTF-8 bytes.",
            fix=f"Shorten content so total entry size is at most {_MAX_ENTRY_BYTES} bytes.",
            exit_code=ExitCode.FAIL,
        )

    raw = b"".join(chunks)
    for bom, label in _DISALLOWED_BOMS:
        if raw.startswith(bom):
            raise SafetyError(
                f"Unsupported {label} encoding in {file_path}",
                fix="Re-save the file as UTF-8 without BOM.",
            )
    try:
        return raw.decode("utf-8")
    except UnicodeError as exc:
        raise SafetyError(
            f"Invalid UTF-8 content in {file_path}: {exc}",
            fix="Re-save the file using valid UTF-8 encoding.",
        ) from exc


def _resolve_body_input(
    repo_root: Path,
    *,
    body: str | None,
    file_path: Path | None,
) -> str:
    if (body is None) == (file_path is None):
        raise ConfigError(
            "Provide exactly one of --body or --file.",
            fix="Pass either --body '<text>' or --file <path>.",
        )
    if body is not None:
        return body
    safe_root = ensure_within_root(repo_root, repo_root)
    assert file_path is not None
    return _read_entry_file_bounded(safe_root, file_path)


def run_memory_add(
    repo_root: Path,
    *,
    scope: str,
    body: str | None,
    file_path: Path | None,
    tags: tuple[str, ...],
) -> tuple[ExitCode, list[GateResult]]:
    """Add an immutable memory entry and return an ack without echoing raw body text."""
    started = time.perf_counter()
    content = _resolve_body_input(repo_root, body=body, file_path=file_path)
    scope_lit = cast(MemoryScope, scope)
    ack = add_memory(repo_root, scope_lit, content, tags=tags)
    finding = Finding(
        path=ack.rel_path,
        line=None,
        rule="memory-added",
        message=f"Stored memory entry {ack.id} ({ack.scope}, {ack.byte_size} bytes)",
        fix=None,
    )
    return ExitCode.PASS, [GateResult("memory-add", "pass", _elapsed_ms(started), (finding,))]


def run_memory_supersede(
    repo_root: Path,
    *,
    old_id: str,
    body: str | None,
    file_path: Path | None,
    tags: tuple[str, ...],
) -> tuple[ExitCode, list[GateResult]]:
    """Supersede an existing memory entry with a new immutable entry in the same scope."""
    started = time.perf_counter()
    content = _resolve_body_input(repo_root, body=body, file_path=file_path)
    ack = supersede_memory(repo_root, old_id, content, tags=tags)
    finding = Finding(
        path=ack.rel_path,
        line=None,
        rule="memory-superseded",
        message=f"Superseded {old_id} with {ack.id} ({ack.scope}, {ack.byte_size} bytes)",
        fix=None,
    )
    return (
        ExitCode.PASS,
        [GateResult("memory-supersede", "pass", _elapsed_ms(started), (finding,))],
    )


def run_memory_recall(
    repo_root: Path,
    *,
    query: str,
    scope: str | None = None,
    max_tokens: int = DEFAULT_RECALL_TOKEN_BUDGET,
    fence: bool = True,
) -> tuple[ExitCode, str, list[GateResult]]:
    """Recall relevant active memory entries with nonce fencing and fail-closed health checks."""
    started = time.perf_counter()
    scope_lit = cast(MemoryScope | None, scope)
    result = recall_memory(repo_root, query, scope=scope_lit, token_budget=max_tokens)
    if result.incomplete_issues:
        findings = tuple(
            Finding(
                path=None,
                line=None,
                rule="memory-incomplete",
                message=f"INCOMPLETE: {issue}",
                fix="Run 'vibe memory doctor' to inspect and fix vault issues.",
            )
            for issue in result.incomplete_issues
        )
        return (
            ExitCode.FAIL,
            "",
            [GateResult("memory-recall", "fail", _elapsed_ms(started), findings)],
        )

    rendered = format_memory_recall(result, fence=fence)
    recall_findings: list[Finding] = []
    if result.entries:
        recall_findings.extend(
            Finding(
                path=entry.rel_path,
                line=None,
                rule="memory-entry",
                message=f"[{entry.id} | {entry.scope}] {_sanitize_fence_text(entry.body)}",
                fix=None,
            )
            for entry in result.entries
        )
    else:
        recall_findings.append(
            Finding(
                path=None,
                line=None,
                rule="memory-recalled",
                message=f"Recalled 0 entries ({result.total_bytes} bytes)",
                fix=None,
            )
        )
    if result.truncated:
        recall_findings.append(
            Finding(
                path=None,
                line=None,
                rule="memory-truncated",
                message=(
                    f"Recall truncated at {result.total_bytes} bytes "
                    f"({len(result.entries)} entries shown)"
                ),
                fix="Narrow the query or pass a higher --max-tokens budget.",
            )
        )
    return (
        ExitCode.PASS,
        rendered,
        [GateResult("memory-recall", "pass", _elapsed_ms(started), tuple(recall_findings))],
    )


def run_memory_history(
    repo_root: Path,
    *,
    entry_id: str,
) -> tuple[ExitCode, list[GateResult]]:
    """Walk the supersedes chain from entry_id to root."""
    started = time.perf_counter()
    chain = memory_history(repo_root, entry_id)
    findings = tuple(
        Finding(
            path=entry.rel_path,
            line=None,
            rule="memory-history",
            message=(
                f"{entry.id} ({entry.scope}, {entry.created_utc}, "
                f"supersedes={entry.supersedes or 'none'})"
            ),
            fix=None,
        )
        for entry in chain
    )
    return ExitCode.PASS, [GateResult("memory-history", "pass", _elapsed_ms(started), findings)]


def run_memory_doctor(repo_root: Path) -> tuple[ExitCode, list[GateResult]]:
    """Validate both memory vault scopes fail-closed."""
    started = time.perf_counter()
    report = doctor_memory(repo_root)
    if report.ok:
        finding = Finding(
            path=None,
            line=None,
            rule="memory-ok",
            message=f"Memory vault healthy ({report.entry_count} entries)",
            fix=None,
        )
        return (
            ExitCode.PASS,
            [GateResult("memory-doctor", "pass", _elapsed_ms(started), (finding,))],
        )
    findings = tuple(
        Finding(
            path=path,
            line=None,
            rule=rule,
            message=f"INCOMPLETE: {message}",
            fix="Repair or remove the invalid memory entry or update .gitignore.",
        )
        for rule, path, message in report.issues
    )
    return ExitCode.FAIL, [GateResult("memory-doctor", "fail", _elapsed_ms(started), findings)]
