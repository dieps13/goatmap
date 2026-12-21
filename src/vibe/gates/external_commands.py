"""Language-agnostic external command runner for `[commands]` in vibe.toml."""

import os
import shlex
import subprocess
import time
from pathlib import Path
from typing import Literal

from vibe.core import (
    CommandSpec,
    Finding,
    GateResult,
    SafetyError,
    VibeConfig,
    ensure_within_root,
    resolve_executable,
)

DEFAULT_COMMAND_TIMEOUT = 300.0
_MAX_DETAIL_CHARS = 200


def _elapsed_ms(started_at: float) -> int:
    return max(0, int((time.perf_counter() - started_at) * 1000))


def _first_output_line(stderr: str, stdout: str, *, default: str) -> str:
    for stream in (stderr, stdout):
        for line in stream.splitlines():
            stripped = line.strip()
            if stripped:
                if len(stripped) > _MAX_DETAIL_CHARS:
                    return stripped[: _MAX_DETAIL_CHARS - 3] + "..."
                return stripped
    return default


def run_external_command(
    repo_root: Path,
    spec: CommandSpec,
    *,
    timeout: float = DEFAULT_COMMAND_TIMEOUT,
) -> GateResult:
    """Execute one configured command without shell=True and normalize 0/1/2 outcomes."""
    started = time.perf_counter()
    try:
        safe_root = ensure_within_root(repo_root, repo_root)
    except SafetyError as exc:
        return GateResult(
            spec.id,
            "error",
            _elapsed_ms(started),
            (
                Finding(
                    path=None,
                    line=None,
                    rule="command-error",
                    message=exc.message,
                    fix=exc.fix,
                ),
            ),
        )

    if not spec.cmd or not spec.cmd[0].strip():
        return GateResult(
            spec.id,
            "error",
            _elapsed_ms(started),
            (
                Finding(
                    path=None,
                    line=None,
                    rule="command-error",
                    message=f"Command '{spec.id}' has an empty executable",
                    fix=f"Set a non-empty 'cmd' array for '{spec.id}' in vibe.toml",
                ),
            ),
        )

    executable = spec.cmd[0]
    resolved = resolve_executable(executable, cwd=safe_root)
    if resolved is None:
        return GateResult(
            spec.id,
            "error",
            _elapsed_ms(started),
            (
                Finding(
                    path=None,
                    line=None,
                    rule="missing-tool",
                    message=f"Missing required executable '{executable}'",
                    fix=f"Install '{executable}' in your active environment or PATH",
                ),
            ),
        )

    try:
        proc = subprocess.run(
            [resolved, *spec.cmd[1:]],
            cwd=safe_root,
            shell=False,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return GateResult(
            spec.id,
            "error",
            _elapsed_ms(started),
            (
                Finding(
                    path=None,
                    line=None,
                    rule="command-timeout",
                    message=f"Command '{spec.id}' timed out after {timeout}s",
                    fix=(
                        f"Optimize '{spec.id}' or verify it does not wait for "
                        "interactive input"
                    ),
                ),
            ),
        )
    except OSError as exc:
        return GateResult(
            spec.id,
            "error",
            _elapsed_ms(started),
            (
                Finding(
                    path=None,
                    line=None,
                    rule="command-error",
                    message=f"Failed to execute '{spec.id}': {exc}",
                    fix=f"Verify '{executable}' installation and permissions",
                ),
            ),
        )

    elapsed = _elapsed_ms(started)
    if proc.returncode == 0:
        return GateResult(spec.id, "pass", elapsed)
    if proc.returncode == 1:
        detail = _first_output_line(
            proc.stderr,
            proc.stdout,
            default=f"Command '{spec.id}' failed (exit 1)",
        )
        quoted = (
            subprocess.list2cmdline(spec.cmd) if os.name == "nt" else shlex.join(spec.cmd)
        )
        return GateResult(
            spec.id,
            "fail",
            elapsed,
            (
                Finding(
                    path=None,
                    line=None,
                    rule="command-failed",
                    message=detail,
                    fix=f"Run '{quoted}' to inspect full output",
                ),
            ),
        )
    detail = _first_output_line(
        proc.stderr,
        proc.stdout,
        default=f"Command '{spec.id}' exited with code {proc.returncode}",
    )
    return GateResult(
        spec.id,
        "error",
        elapsed,
        (
            Finding(
                path=None,
                line=None,
                rule="command-error",
                message=detail,
                fix=f"Verify configuration and invocation for '{spec.id}'",
            ),
        ),
    )


def run_external_commands(
    repo_root: Path,
    config: VibeConfig,
    *,
    stage: Literal["fast", "full"] = "full",
    timeout: float = DEFAULT_COMMAND_TIMEOUT,
) -> list[GateResult]:
    """Run configured `[commands].fast` (and `.full` for full stage) sequentially."""
    selected = (
        config.commands.fast
        if stage == "fast"
        else (*config.commands.fast, *config.commands.full)
    )
    return [run_external_command(repo_root, spec, timeout=timeout) for spec in selected]
