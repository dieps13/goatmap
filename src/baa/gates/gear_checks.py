"""Gear checks runner executing repository scripts under goat/gear/*.py."""

import sys
import time
from pathlib import Path

from baa.core import (
    GEAR_DIR_REL_PATH,
    BaaConfig,
    ConfigError,
    Finding,
    GateResult,
    SafetyError,
    elapsed_ms,
    ensure_within_root,
)
from baa.gates.external_commands import (
    first_output_line,
    run_subprocess_tree,
)

_CHECK_ID = "gear-checks"


def _discover_scripts(safe_root: Path) -> list[Path]:
    checks_dir = ensure_within_root(safe_root, safe_root / GEAR_DIR_REL_PATH)
    if not checks_dir.exists():
        return []
    if not checks_dir.is_dir():
        raise SafetyError(
            f"{GEAR_DIR_REL_PATH} is not a directory.",
            fix=f"Replace {GEAR_DIR_REL_PATH} with a directory.",
        )

    try:
        entries = sorted(
            (entry for entry in checks_dir.iterdir() if entry.name.endswith(".py")),
            key=lambda entry: entry.name,
        )
    except OSError as exc:
        raise SafetyError(
            f"Cannot list {GEAR_DIR_REL_PATH}: {exc}",
            fix=f"Check directory permissions for {GEAR_DIR_REL_PATH}.",
        ) from exc

    scripts: list[Path] = []
    for entry in entries:
        script = ensure_within_root(safe_root, entry)
        if script.is_file():
            scripts.append(script)
    return scripts


def run_gear_checks(
    repo_root: Path,
    config: BaaConfig,
    *,
    timeout: float = 30.0,
    base: str | None = None,
) -> GateResult:
    """Discover and sequentially run goat/gear/*.py with containment and timeouts."""
    started = time.perf_counter()
    del config
    findings: list[Finding] = []
    extra_env = {"GOAT_BASE_REF": base} if base is not None else None
    try:
        safe_root = ensure_within_root(repo_root, repo_root)
        scripts = _discover_scripts(safe_root)
    except (SafetyError, ConfigError) as exc:
        return GateResult(
            _CHECK_ID,
            "error",
            elapsed_ms(started),
            (
                Finding(
                    path=None,
                    line=None,
                    rule="gear-checks-error",
                    message=exc.message,
                    fix=exc.fix,
                ),
            ),
        )

    for script in scripts:
        rel = script.relative_to(safe_root).as_posix()
        try:
            outcome = run_subprocess_tree(
                [sys.executable, str(script)],
                cwd=safe_root,
                timeout=timeout,
                extra_env=extra_env,
            )
        except OSError as exc:
            findings.append(
                Finding(
                    path=rel,
                    line=None,
                    rule="gear-check-error",
                    message=f"Failed to execute gear check: {exc}",
                    fix=f"Check script permissions for {rel}",
                )
            )
            continue

        if outcome is None:
            findings.append(
                Finding(
                    path=rel,
                    line=None,
                    rule="gear-check-error",
                    message=f"Gear check timed out after {timeout}s",
                    fix=f"Optimize {rel} to finish within {timeout}s",
                )
            )
            continue

        returncode, stdout, stderr = outcome
        if returncode == 0:
            continue
        if returncode == 1:
            findings.append(
                Finding(
                    path=rel,
                    line=None,
                    rule="gear-check-failed",
                    message=first_output_line(
                        stderr,
                        stdout,
                        default="Gear check failed (exit 1)",
                    ),
                    fix=f"Fix the issue reported by {rel}",
                )
            )
        else:
            findings.append(
                Finding(
                    path=rel,
                    line=None,
                    rule="gear-check-error",
                    message=first_output_line(
                        stderr,
                        stdout,
                        default=f"Gear check exited with code {returncode}",
                    ),
                    fix=f"Ensure {rel} exits 0 on pass or 1 on failure",
                )
            )

    if any(finding.rule == "gear-check-error" for finding in findings):
        return GateResult(_CHECK_ID, "error", elapsed_ms(started), tuple(findings))
    if any(finding.rule == "gear-check-failed" for finding in findings):
        return GateResult(_CHECK_ID, "fail", elapsed_ms(started), tuple(findings))
    return GateResult(_CHECK_ID, "pass", elapsed_ms(started))
