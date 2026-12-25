"""Gear checks runner executing repository scripts under goat/gear/*.py."""

import contextlib
import subprocess
import sys
import time
from pathlib import Path

from goatmap.core import (
    GEAR_DIR_REL_PATH,
    ConfigError,
    Finding,
    GateResult,
    GoatMapConfig,
    SafetyError,
    ensure_within_root,
)
from goatmap.gates.external_commands import (
    child_env,
    first_output_line,
    terminate_process_tree,
)

_CHECK_ID = "gear-checks"


def _elapsed_ms(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)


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
    config: GoatMapConfig,
    *,
    timeout: float = 30.0,
) -> GateResult:
    """Discover and sequentially run goat/gear/*.py with containment and timeouts."""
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
                    rule="gear-checks-error",
                    message=exc.message,
                    fix=exc.fix,
                ),
            ),
        )

    for script in scripts:
        rel = script.relative_to(safe_root).as_posix()
        try:
            cmd_argv = [sys.executable, str(script)]
            proc_env = child_env()
            if sys.platform == "win32":
                proc = subprocess.Popen(
                    cmd_argv,
                    cwd=safe_root,
                    env=proc_env,
                    shell=False,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
                )
            else:
                proc = subprocess.Popen(
                    cmd_argv,
                    cwd=safe_root,
                    env=proc_env,
                    shell=False,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    start_new_session=True,
                )
            try:
                stdout, stderr = proc.communicate(timeout=timeout)
            except subprocess.TimeoutExpired:
                terminate_process_tree(proc)
                try:
                    proc.communicate(timeout=5.0)
                except (subprocess.TimeoutExpired, OSError):
                    if proc.stdout is not None:
                        with contextlib.suppress(OSError):
                            proc.stdout.close()
                    if proc.stderr is not None:
                        with contextlib.suppress(OSError):
                            proc.stderr.close()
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

        if proc.returncode == 0:
            continue
        if proc.returncode == 1:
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
                        default=f"Gear check exited with code {proc.returncode}",
                    ),
                    fix=f"Ensure {rel} exits 0 on pass or 1 on failure",
                )
            )

    if any(finding.rule == "gear-check-error" for finding in findings):
        return GateResult(_CHECK_ID, "error", _elapsed_ms(started), tuple(findings))
    if any(finding.rule == "gear-check-failed" for finding in findings):
        return GateResult(_CHECK_ID, "fail", _elapsed_ms(started), tuple(findings))
    return GateResult(_CHECK_ID, "pass", _elapsed_ms(started))
