"""Safety scan check for sensitive files, hardcoded secrets, and hidden Unicode."""

import codecs
import os
import re
import time
from pathlib import Path
from typing import Protocol

from baa.core import (
    CAMP_DIR_REL_PATH,
    GOAT_DIR,
    LITERATURE_ARCHIVE_REL_PATHS,
    BaaConfig,
    ConfigError,
    Finding,
    GateResult,
    GitError,
    SafetyError,
    elapsed_ms,
    ensure_within_root,
    list_repo_files,
)

_CHECK_ID = "safety"
_BINARY_PROBE_BYTES = 8192
_STREAM_CHUNK_BYTES = 65_536
_PDF_MAGIC = b"%PDF-"
_UTF8_BOM = b"\xef\xbb\xbf"
_LINE_BREAK_RE = re.compile(r"\r\n|\r|\n")


class _ReadableBytes(Protocol):
    def read(self, size: int = -1, /) -> bytes: ...

_HIDDEN_UNICODE_RE = re.compile(
    r"[\u00ad\u115f\u1160\u180e\u200b-\u200f\u202a-\u202e"
    r"\u2060-\u2064\u2066-\u206f\u3164\ufeff"
    r"\U000e0000-\U000e007f\U000e0100-\U000e01ef]"
)
_SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("secret-aws-key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    (
        "secret-github-token",
        re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9_]{36,}|github_pat_[A-Za-z0-9_]{22,})\b"),
    ),
    ("secret-private-key", re.compile(r"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----")),
    (
        "secret-jwt",
        re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),
    ),
    (
        "secret-api-token",
        re.compile(
            r"\b(?:sk-(?:live|proj|ant)-[A-Za-z0-9_-]{20,}"
            r"|xox[baprs]-[0-9A-Za-z-]{10,}"
            r"|AIza[0-9A-Za-z_-]{35})\b"
        ),
    ),
)


def _is_sensitive_filename(name: str) -> bool:
    """Return True for bare dotfiles and key files that must not be unignored."""
    lower = name.lower()
    return (
        lower == ".env"
        or (lower.startswith(".env.") and lower != ".env.example")
        or lower.endswith(".pem")
        or lower.endswith(".key")
    )


def _is_atomic_temp_name(name: str) -> bool:
    return name.startswith(".") and name.endswith(".tmp")


def _is_skipped_path(rel: str) -> bool:
    return (
        rel == CAMP_DIR_REL_PATH
        or rel.startswith(f"{CAMP_DIR_REL_PATH}/")
        or any(
            rel == prefix or rel.startswith(f"{prefix}/")
            for prefix in LITERATURE_ARCHIVE_REL_PATHS
        )
    )


def _walk_goat_files(safe_root: Path) -> list[str]:
    """Walk goat/ safely (excluding camp/ and literature/archive/) for --local excluded files."""
    goat_dir = ensure_within_root(safe_root, safe_root / GOAT_DIR)
    if not goat_dir.exists() or not goat_dir.is_dir():
        return []
    found: list[str] = []

    def visit(directory: Path) -> None:
        for entry in sorted(directory.iterdir(), key=lambda path: path.name):
            checked = ensure_within_root(safe_root, entry)
            rel = checked.relative_to(safe_root).as_posix()
            if _is_skipped_path(rel):
                continue
            if checked.is_dir():
                visit(checked)
            elif checked.is_file() and not _is_atomic_temp_name(checked.name):
                found.append(rel)

    visit(goat_dir)
    return found


def _scan_line(rel: str, line_no: int, line: str, findings: list[Finding]) -> None:
    """Scan a single decoded line for hidden Unicode and secret patterns without echoing values."""
    if _HIDDEN_UNICODE_RE.search(line):
        findings.append(
            Finding(
                path=rel,
                line=line_no,
                rule="hidden-unicode",
                message="Hidden or bidirectional Unicode control character detected",
                fix="Remove invisible or bidirectional control characters",
            )
        )
    for rule_id, pattern in _SECRET_PATTERNS:
        if pattern.search(line):
            findings.append(
                Finding(
                    path=rel,
                    line=line_no,
                    rule=rule_id,
                    message="Potential hardcoded credential detected",
                    fix="Remove credential, rotate secret, and load via environment",
                )
            )


def _scan_stream(rel: str, head: bytes, handle: _ReadableBytes) -> list[Finding]:
    """Stream-decode UTF-8 chunks and scan lines without loading entire files into memory."""
    findings: list[Finding] = []
    decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
    buffer = ""
    line_no = 0
    pending_cr = False

    def feed(text: str, *, is_eof: bool) -> None:
        nonlocal buffer, line_no, pending_cr
        if pending_cr:
            if text.startswith("\n"):
                text = text[1:]
            pending_cr = False
        buffer += text
        start = 0
        for match in _LINE_BREAK_RE.finditer(buffer):
            line_no += 1
            _scan_line(rel, line_no, buffer[start : match.start()], findings)
            start = match.end()
            if match.group(0) == "\r" and match.end() == len(buffer) and not is_eof:
                pending_cr = True
        buffer = buffer[start:]
        if is_eof and buffer:
            line_no += 1
            _scan_line(rel, line_no, buffer, findings)
            buffer = ""

    first_chunk = head[len(_UTF8_BOM) :] if head.startswith(_UTF8_BOM) else head
    if first_chunk:
        feed(decoder.decode(first_chunk, final=False), is_eof=False)
    while True:
        chunk = handle.read(_STREAM_CHUNK_BYTES)
        if not chunk:
            break
        feed(decoder.decode(chunk, final=False), is_eof=False)
    feed(decoder.decode(b"", final=True), is_eof=True)
    return findings


def run_safety_scan(repo_root: Path, config: BaaConfig) -> GateResult:
    """Scan tracked, non-ignored, and goat/ files (excluding camp/, literature/archive/)."""
    started = time.perf_counter()
    del config
    findings: list[Finding] = []
    try:
        safe_root = ensure_within_root(repo_root, repo_root)
        candidates = sorted({*list_repo_files(safe_root), *_walk_goat_files(safe_root)})
        for rel in candidates:
            if _is_skipped_path(rel) or _is_atomic_temp_name(Path(rel).name):
                continue
            target = ensure_within_root(safe_root, Path(rel))
            if not os.path.lexists(target) or not target.is_file():
                continue
            if _is_sensitive_filename(target.name):
                findings.append(
                    Finding(
                        path=rel,
                        line=None,
                        rule="sensitive-file",
                        message="Sensitive file detected",
                        fix="Remove the file or add it to .gitignore",
                    )
                )
                continue
            try:
                with target.open("rb") as handle:
                    head = handle.read(_BINARY_PROBE_BYTES)
                    if b"\x00" in head or head.startswith(_PDF_MAGIC):
                        continue
                    findings.extend(_scan_stream(rel, head, handle))
            except FileNotFoundError:
                continue
            except OSError as exc:
                raise SafetyError(
                    f"Cannot read file {rel}: {exc}",
                    fix="Verify the file exists and is readable.",
                ) from exc
    except (GitError, SafetyError, ConfigError) as exc:
        return GateResult(
            _CHECK_ID,
            "error",
            elapsed_ms(started),
            (
                Finding(
                    path=None,
                    line=None,
                    rule="safety-error",
                    message=exc.message,
                    fix=exc.fix,
                ),
            ),
        )

    status = "fail" if findings else "pass"
    return GateResult(_CHECK_ID, status, elapsed_ms(started), tuple(findings))
