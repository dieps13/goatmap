"""Language-agnostic external command runner for [commands] in goat/config.toml."""

import contextlib
import os
import re
import shlex
import signal
import subprocess
import sys
import time
from pathlib import Path

from baa.core import (
    CONFIG_REL_PATH,
    BaaConfig,
    CommandSpec,
    Finding,
    GateResult,
    SafetyError,
    elapsed_ms,
    ensure_within_root,
    resolve_executable,
)

_MAX_DETAIL_CHARS = 200
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f-\x9f]+")


def _sanitize_output_text(text: str) -> str:
    return _CONTROL_CHARS_RE.sub(" ", text).strip()


def child_env(extra_env: dict[str, str] | None = None) -> dict[str, str]:
    env = dict(os.environ)
    env.pop("PYTEST_CURRENT_TEST", None)
    if extra_env:
        env.update(extra_env)
    return env


def _venv_env_for_executable(resolved: str) -> dict[str, str] | None:
    exe_path = Path(resolved)
    bin_dir = exe_path.parent
    venv_dir = bin_dir.parent
    if bin_dir.name not in {"Scripts", "bin"}:
        return None
    if venv_dir.name != ".venv" and not (venv_dir / "pyvenv.cfg").is_file():
        return None
    bin_str = str(bin_dir)
    cur_path = os.environ.get("PATH", "")
    first_entry = cur_path.split(os.pathsep, 1)[0].strip('"') if cur_path else ""
    if first_entry and (
        os.path.normcase(os.path.normpath(first_entry))
        == os.path.normcase(os.path.normpath(bin_str))
    ):
        new_path = cur_path
    else:
        new_path = f"{bin_str}{os.pathsep}{cur_path}" if cur_path else bin_str
    return {"VIRTUAL_ENV": str(venv_dir), "PATH": new_path}


def terminate_process_tree(proc: subprocess.Popen[str]) -> None:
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


def first_output_line(stderr: str, stdout: str, *, default: str) -> str:
    for stream in (stderr, stdout):
        for line in stream.splitlines():
            stripped = _sanitize_output_text(line)
            if stripped:
                if len(stripped) > _MAX_DETAIL_CHARS:
                    return stripped[: _MAX_DETAIL_CHARS - 3] + "..."
                return stripped
    return default


def run_subprocess_tree(
    cmd_argv: list[str],
    *,
    cwd: Path,
    timeout: float,
    extra_env: dict[str, str] | None = None,
) -> tuple[int, str, str] | None:
    """Run cmd_argv in its own process group; return (rc, stdout, stderr) or None on timeout."""
    proc_env = child_env(extra_env)
    if sys.platform == "win32":
        proc = subprocess.Popen(
            cmd_argv,
            cwd=cwd,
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
            cwd=cwd,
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
        return None
    return proc.returncode, stdout, stderr


def run_external_command(
    repo_root: Path,
    spec: CommandSpec,
    *,
    timeout: float | None = None,
) -> GateResult:
    """Execute one configured command without shell=True and normalize 0/1/2 outcomes."""
    started = time.perf_counter()
    effective_timeout = spec.timeout if timeout is None else timeout
    try:
        safe_root = ensure_within_root(repo_root, repo_root)
    except SafetyError as exc:
        return GateResult(
            spec.id,
            "error",
            elapsed_ms(started),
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
            elapsed_ms(started),
            (
                Finding(
                    path=None,
                    line=None,
                    rule="command-error",
                    message=f"Command '{spec.id}' has an empty executable",
                    fix=f"Set a non-empty 'cmd' array for '{spec.id}' in {CONFIG_REL_PATH}",
                ),
            ),
        )

    executable = spec.cmd[0]
    resolved = resolve_executable(executable, cwd=safe_root)
    if resolved is None:
        return GateResult(
            spec.id,
            "error",
            elapsed_ms(started),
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
        outcome = run_subprocess_tree(
            [resolved, *spec.cmd[1:]],
            cwd=safe_root,
            timeout=effective_timeout,
            extra_env=_venv_env_for_executable(resolved),
        )
    except OSError as exc:
        return GateResult(
            spec.id,
            "error",
            elapsed_ms(started),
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

    if outcome is None:
        return GateResult(
            spec.id,
            "error",
            elapsed_ms(started),
            (
                Finding(
                    path=None,
                    line=None,
                    rule="command-timeout",
                    message=f"Command '{spec.id}' timed out after {effective_timeout}s",
                    fix=(
                        f"Optimize '{spec.id}' or raise its timeout in {CONFIG_REL_PATH}"
                    ),
                ),
            ),
        )

    returncode, stdout, stderr = outcome
    elapsed = elapsed_ms(started)
    if returncode == 0:
        return GateResult(spec.id, "pass", elapsed)
    if returncode == 1:
        detail = first_output_line(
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
    detail = first_output_line(
        stderr,
        stdout,
        default=f"Command '{spec.id}' exited with code {returncode}",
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
    config: BaaConfig,
    *,
    fast: bool = False,
    timeout: float | None = None,
) -> list[GateResult]:
    """Run configured [commands].fast (and .full when fast=False) sequentially."""
    selected = config.commands.fast if fast else (*config.commands.fast, *config.commands.full)
    return [run_external_command(repo_root, spec, timeout=timeout) for spec in selected]
