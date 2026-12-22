"""Language-agnostic external command runner for `[commands]` in vibe.toml."""

import contextlib
import os
import re
import shlex
import signal
import subprocess
import sys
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
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f-\x9f]+")


def _elapsed_ms(started_at: float) -> int:
    return max(0, int((time.perf_counter() - started_at) * 1000))


def _sanitize_output_text(text: str) -> str:
    return _CONTROL_CHARS_RE.sub(" ", text).strip()


def _child_env() -> dict[str, str]:
    env = dict(os.environ)
    env.pop("PYTEST_CURRENT_TEST", None)
    return env


def _terminate_process_tree(proc: subprocess.Popen[str]) -> None:
    if sys.platform == "win32":
        system_root = os.environ.get("SystemRoot", r"C:\Windows")
        taskkill = Path(system_root) / "System32" / "taskkill.exe"
        taskkill_cmd = str(taskkill) if taskkill.is_file() else "taskkill"
        with contextlib.suppress(OSError, subprocess.TimeoutExpired):
            subprocess.run(
                [taskkill_cmd, "/PID", str(proc.pid), "/T", "/F"],
                shell=False,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=5.0,
                creationflags=subprocess.CREATE_NO_WINDOW,
                check=False,
            )
    else:
        with contextlib.suppress(OSError):
            os.killpg(proc.pid, signal.SIGKILL)
    with contextlib.suppress(OSError):
        proc.kill()


def _first_output_line(stderr: str, stdout: str, *, default: str) -> str:
    for stream in (stderr, stdout):
        for line in stream.splitlines():
            stripped = _sanitize_output_text(line)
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
        cmd_argv = [resolved, *spec.cmd[1:]]
        child_env = _child_env()
        if sys.platform == "win32":
            proc = subprocess.Popen(
                cmd_argv,
                cwd=safe_root,
                env=child_env,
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
                env=child_env,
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
            _terminate_process_tree(proc)
            try:
                proc.communicate(timeout=5.0)
            except (subprocess.TimeoutExpired, OSError):
                if proc.stdout is not None:
                    with contextlib.suppress(OSError):
                        proc.stdout.close()
                if proc.stderr is not None:
                    with contextlib.suppress(OSError):
                        proc.stderr.close()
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
            stderr,
            stdout,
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
        stderr,
        stdout,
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
