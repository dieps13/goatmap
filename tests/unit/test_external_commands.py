"""Unit tests for vibe.gates.external_commands."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from vibe.core import (
    CommandsConfig,
    CommandSpec,
    GatesConfig,
    PathsConfig,
    RepoConfig,
    VibeConfig,
)
from vibe.gates import run_external_command, run_external_commands


def _make_config(
    *,
    fast: tuple[CommandSpec, ...] = (),
    full: tuple[CommandSpec, ...] = (),
) -> VibeConfig:
    return VibeConfig(
        version=1,
        repo=RepoConfig(),
        paths=PathsConfig(),
        gates=GatesConfig(),
        commands=CommandsConfig(fast=fast, full=full),
    )


def test_run_external_commands_stage_filtering_and_shell_false(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[list[str], bool]] = []
    real_popen = subprocess.Popen

    class SpyPopen:
        def __init__(
            self,
            cmd: list[str],
            *,
            cwd: Path,
            env: dict[str, str],
            shell: bool,
            stdin: int,
            stdout: int,
            stderr: int,
            text: bool,
            encoding: str,
            errors: str,
            creationflags: int = 0,
            start_new_session: bool = False,
        ) -> None:
            assert stdin == subprocess.DEVNULL
            assert "PYTEST_CURRENT_TEST" not in env
            calls.append((list(cmd), shell))
            if sys.platform == "win32":
                self._proc = real_popen(
                    cmd,
                    cwd=cwd,
                    env=env,
                    shell=shell,
                    stdin=stdin,
                    stdout=stdout,
                    stderr=stderr,
                    text=text,
                    encoding=encoding,
                    errors=errors,
                    creationflags=creationflags,
                )
            else:
                self._proc = real_popen(
                    cmd,
                    cwd=cwd,
                    env=env,
                    shell=shell,
                    stdin=stdin,
                    stdout=stdout,
                    stderr=stderr,
                    text=text,
                    encoding=encoding,
                    errors=errors,
                    start_new_session=start_new_session,
                )

        @property
        def pid(self) -> int:
            return self._proc.pid

        @property
        def returncode(self) -> int:
            return self._proc.returncode

        def communicate(self, timeout: float | None = None) -> tuple[str, str]:
            return self._proc.communicate(timeout=timeout)

        def kill(self) -> None:
            self._proc.kill()

    monkeypatch.setenv("PYTEST_CURRENT_TEST", "dummy::test")
    monkeypatch.setattr(subprocess, "Popen", SpyPopen)
    cfg = _make_config(
        fast=(CommandSpec("fast-cmd", (sys.executable, "-c", "raise SystemExit(0)")),),
        full=(CommandSpec("full-cmd", (sys.executable, "-c", "raise SystemExit(0)")),),
    )

    fast_results = run_external_commands(tmp_path, cfg, stage="fast")
    assert [res.id for res in fast_results] == ["fast-cmd"]
    assert all(res.status == "pass" for res in fast_results)
    assert calls[-1][1] is False

    calls.clear()
    full_results = run_external_commands(tmp_path, cfg, stage="full")
    assert [res.id for res in full_results] == ["fast-cmd", "full-cmd"]
    assert all(res.status == "pass" for res in full_results)
    assert all(shell_flag is False for _, shell_flag in calls)


def test_run_external_command_exit_one_fails_and_truncates_output(tmp_path: Path) -> None:
    long_line = "x" * 260
    stderr_script = f"import sys; sys.stderr.write('{long_line}\\n'); raise SystemExit(1)"
    spec_stderr = CommandSpec("fail-stderr", (sys.executable, "-c", stderr_script))
    res_stderr = run_external_command(tmp_path, spec_stderr)
    assert res_stderr.status == "fail"
    assert len(res_stderr.findings) == 1
    assert res_stderr.findings[0].rule == "command-failed"
    assert len(res_stderr.findings[0].message) == 200
    assert res_stderr.findings[0].message.endswith("...")

    spec_stdout = CommandSpec(
        "fail-stdout",
        (sys.executable, "-c", "print('violation detail'); raise SystemExit(1)"),
    )
    res_stdout = run_external_command(tmp_path, spec_stdout)
    assert res_stdout.status == "fail"
    assert res_stdout.findings[0].message == "violation detail"

    ctrl_script = (
        "import sys; sys.stderr.write('\\x1b[31merr\\x07\\x9b31m\\r\\n'); raise SystemExit(1)"
    )
    res_ctrl = run_external_command(
        tmp_path,
        CommandSpec("fail-ctrl", (sys.executable, "-c", ctrl_script)),
    )
    assert res_ctrl.status == "fail"
    msg = res_ctrl.findings[0].message
    assert "\x1b" not in msg
    assert "\x07" not in msg
    assert "\x9b" not in msg
    assert "\r" not in msg
    assert "\n" not in msg


def test_run_external_command_error_cases(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    missing = run_external_command(
        tmp_path,
        CommandSpec("missing", ("definitely_missing_vibe_tool_xyz_123",)),
    )
    assert missing.status == "error"
    assert missing.findings[0].rule == "missing-tool"

    exit_three = run_external_command(
        tmp_path,
        CommandSpec("bad-exit", (sys.executable, "-c", "raise SystemExit(3)")),
    )
    assert exit_three.status == "error"
    assert exit_three.findings[0].rule == "command-error"

    timed_out = run_external_command(
        tmp_path,
        CommandSpec("slow", (sys.executable, "-c", "import time; time.sleep(2.0)")),
        timeout=0.2,
    )
    assert timed_out.status == "error"
    assert timed_out.findings[0].rule == "command-timeout"

    def raise_os_error(*_args: object, **_kwargs: object) -> object:
        raise OSError("permission denied")

    monkeypatch.setattr(subprocess, "Popen", raise_os_error)
    os_err = run_external_command(
        tmp_path,
        CommandSpec("os-err", (sys.executable, "--version")),
    )
    assert os_err.status == "error"
    assert os_err.findings[0].rule == "command-error"
    monkeypatch.undo()

    real_is_symlink = Path.is_symlink

    def fake_root_symlink(self: Path) -> bool:
        if self == tmp_path:
            return True
        return real_is_symlink(self)

    monkeypatch.setattr(Path, "is_symlink", fake_root_symlink)
    sym_err = run_external_command(
        tmp_path,
        CommandSpec("sym-root", (sys.executable, "--version")),
    )
    assert sym_err.status == "error"
    assert sym_err.findings[0].rule == "command-error"


def test_run_external_command_strips_pytest_env_in_real_child(tmp_path: Path) -> None:
    assert "PYTEST_CURRENT_TEST" in os.environ
    script = (
        "import os, sys; "
        "sys.exit(1 if 'PYTEST_CURRENT_TEST' in os.environ else 0)"
    )
    res = run_external_command(
        tmp_path,
        CommandSpec("env-check", (sys.executable, "-c", script)),
    )
    assert res.status == "pass"


def _pid_is_alive(pid: int) -> bool:
    if sys.platform == "win32":
        proc = subprocess.run(
            ["tasklist", "/FI", f"PID eq {pid}", "/NH"],
            shell=False,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5.0,
            check=False,
        )
        return str(pid) in proc.stdout
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def test_run_external_command_timeout_kills_child_process_tree(tmp_path: Path) -> None:
    pid_file = tmp_path / "child.pid"
    parent_script = (
        "import pathlib, subprocess, sys, time; "
        f"p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)']); "
        f"pathlib.Path({str(pid_file)!r}).write_text(str(p.pid), encoding='utf-8'); "
        "time.sleep(30)"
    )
    res = run_external_command(
        tmp_path,
        CommandSpec("tree-slow", (sys.executable, "-c", parent_script)),
        timeout=0.8,
    )
    assert res.status == "error"
    assert res.findings[0].rule == "command-timeout"
    assert pid_file.is_file()
    child_pid = int(pid_file.read_text(encoding="utf-8").strip())
    assert not _pid_is_alive(child_pid)
