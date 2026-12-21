"""Unit tests for vibe.gates.external_commands."""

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
    real_run = subprocess.run

    def spy_run(
        cmd: list[str],
        *,
        cwd: Path,
        shell: bool,
        stdin: int,
        capture_output: bool,
        text: bool,
        encoding: str,
        errors: str,
        timeout: float,
        check: bool,
    ) -> subprocess.CompletedProcess[str]:
        assert stdin == subprocess.DEVNULL
        calls.append((list(cmd), shell))
        return real_run(
            cmd,
            cwd=cwd,
            shell=shell,
            stdin=stdin,
            capture_output=capture_output,
            text=text,
            encoding=encoding,
            errors=errors,
            timeout=timeout,
            check=check,
        )

    monkeypatch.setattr(subprocess, "run", spy_run)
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

    monkeypatch.setattr(subprocess, "run", raise_os_error)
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
