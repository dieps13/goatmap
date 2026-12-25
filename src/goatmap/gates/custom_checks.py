"""Custom checks runner executing repository scripts under goat/tools/checks/*.py."""

import subprocess
import sys
import time
from pathlib import Path

from goatmap.core import (
    TOOLS_CHECKS_REL_PATH,
    ConfigError,
    Finding,
    GateResult,
    GoatMapConfig,
    SafetyError,
    ensure_within_root,
)

_CHECK_ID = "tools-checks"
_MAX_MESSAGE_LEN = 200


def _elapsed_ms(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)


def _first_output_line(stderr: str, stdout: str) -> str:
    for stream in (stderr, stdout):
        for line in stream.splitlines():
            stripped = line.strip()
            if stripped:
                return stripped[:_MAX_MESSAGE_LEN]
    return "Custom check failed (exit 1)"


def _discover_scripts(safe_root: Path) -> list[Path]:
    checks_dir = ensure_within_root(safe_root, safe_root / TOOLS_CHECKS_REL_PATH)
    if not checks_dir.exists():
        return []
    if not checks_dir.is_dir():
        raise SafetyError(
            f"{TOOLS_CHECKS_REL_PATH} is not a directory.",
            fix=f"Replace {TOOLS_CHECKS_REL_PATH} with a directory.",
        )

    try:
        entries = sorted(
            (entry for entry in checks_dir.iterdir() if entry.name.endswith(".py")),
            key=lambda entry: entry.name,
        )
    except OSError as exc:
        raise SafetyError(
            f"Cannot list {TOOLS_CHECKS_REL_PATH}: {exc}",
            fix=f"Check directory permissions for {TOOLS_CHECKS_REL_PATH}.",
        ) from exc

    scripts: list[Path] = []
    for entry in entries:
        script = ensure_within_root(safe_root, entry)
        if script.is_file():
            scripts.append(script)
    return scripts


def run_custom_checks(
    repo_root: Path,
    config: GoatMapConfig,
    *,
    timeout: float = 30.0,
) -> GateResult:
    """Discover and sequentially run goat/tools/checks/*.py with containment and timeouts."""
    started = time.perf_counter()
    del config
    findings: list[Finding] = []
    try:
        safe_root = ensure_within_root(repo_root, repo_root)
        scripts = _discover_scripts(safe_root)
    except (SafetyError, ConfigError) as exc:
        return GateResult(
            _CHECK_ID,
            "error",
            _elapsed_ms(started),
            (
                Finding(
                    path=None,
                    line=None,
                    rule="tools-checks-error",
                    message=exc.message,
                    fix=exc.fix,
                ),
            ),
        )

    for script in scripts:
        rel = script.relative_to(safe_root).as_posix()
        try:
            proc = subprocess.run(
                [sys.executable, str(script)],
                cwd=safe_root,
                shell=False,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired:
            findings.append(
                Finding(
                    path=rel,
                    line=None,
                    rule="tools-check-error",
                    message=f"Custom check timed out after {timeout}s",
                    fix=f"Optimize {rel} to finish within {timeout}s",
                )
            )
            continue
        except OSError as exc:
            findings.append(
                Finding(
                    path=rel,
                    line=None,
                    rule="tools-check-error",
                    message=f"Failed to execute custom check: {exc}",
                    fix=f"Check script permissions for {rel}",
                )
            )
            continue

        if proc.returncode == 0:
            continue
        if proc.returncode == 1:
            findings.append(
                Finding(
                    path=rel,
                    line=None,
                    rule="tools-check-failed",
                    message=_first_output_line(proc.stderr, proc.stdout),
                    fix=f"Fix the issue reported by {rel}",
                )
            )
        else:
            findings.append(
                Finding(
                    path=rel,
                    line=None,
                    rule="tools-check-error",
                    message=f"Custom check exited with code {proc.returncode}",
                    fix=f"Ensure {rel} exits 0 on pass or 1 on failure",
                )
            )

    if any(finding.rule == "tools-check-error" for finding in findings):
        return GateResult(_CHECK_ID, "error", _elapsed_ms(started), tuple(findings))
    if any(finding.rule == "tools-check-failed" for finding in findings):
        return GateResult(_CHECK_ID, "fail", _elapsed_ms(started), tuple(findings))
    return GateResult(_CHECK_ID, "pass", _elapsed_ms(started))
