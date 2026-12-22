"""Safety scan gate for sensitive files, hardcoded secrets, and hidden Unicode."""

import re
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
    list_repo_files,
)

_GATE_ID = "safety-scan"
_BINARY_PROBE_BYTES = 8192
_UTF8_BOM = b"\xef\xbb\xbf"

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


def _elapsed_ms(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)


def _scan_text_lines(rel: str, text: str) -> list[Finding]:
    """Scan decoded text lines for hidden Unicode and secret patterns without echoing values."""
    findings: list[Finding] = []
    for line_no, line in enumerate(text.splitlines(), 1):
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
    return findings


def run_safety_scan(repo_root: Path, config: VibeConfig) -> GateResult:
    """Scan tracked and non-ignored untracked files for secrets, sensitive files, and bidi chars."""
    started = time.perf_counter()
    del config
    findings: list[Finding] = []
    try:
        safe_root = ensure_within_root(repo_root, repo_root)
        for rel in list_repo_files(safe_root):
            target = ensure_within_root(safe_root, Path(rel))
            if not target.is_file():
                continue
            if _is_sensitive_filename(target.name):
                findings.append(
                    Finding(
                        path=rel,
                        line=None,
                        rule="sensitive-file",
                        message="Unignored sensitive file detected",
                        fix="Remove the file or add it to .gitignore",
                    )
                )
                continue
            try:
                raw = target.read_bytes()
            except OSError as exc:
                raise SafetyError(
                    f"Cannot read file {rel}: {exc}",
                    fix="Verify the file exists and is readable.",
                ) from exc
            if b"\x00" in raw[:_BINARY_PROBE_BYTES]:
                continue
            if raw.startswith(_UTF8_BOM):
                raw = raw[len(_UTF8_BOM) :]
            text = raw.decode("utf-8", errors="replace")
            findings.extend(_scan_text_lines(rel, text))
    except (GitError, SafetyError, ConfigError) as exc:
        return GateResult(
            _GATE_ID,
            "error",
            _elapsed_ms(started),
            (
                Finding(
                    path=None,
                    line=None,
                    rule="safety-scan-error",
                    message=exc.message,
                    fix=exc.fix,
                ),
            ),
        )

    status = "fail" if findings else "pass"
    return GateResult(_GATE_ID, status, _elapsed_ms(started), tuple(findings))
