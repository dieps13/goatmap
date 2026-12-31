"""Unit tests for baa.gates.external_commands."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from baa.core import (
    BaaConfig,
    BudgetsConfig,
    CampConfig,
    CommandsConfig,
    CommandSpec,
    DagConfig,
    ProtectedConfig,
)
from baa.gates import run_external_command, run_external_commands


def _make_config(
    *,
    fast: tuple[CommandSpec, ...] = (),
    full: tuple[CommandSpec, ...] = (),
) -> BaaConfig:
    return BaaConfig(
        version=2,
        budgets=BudgetsConfig(),
        dag=DagConfig(),
        protected=ProtectedConfig(),
        camp=CampConfig(),
        commands=CommandsConfig(fast=fast, full=full),
    )


def test_run_external_commands_fast_vs_full_and_shell_false(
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

    fast_results = run_external_commands(tmp_path, cfg, fast=True)
    assert [res.id for res in fast_results] == ["fast-cmd"]
    assert all(res.status == "pass" for res in fast_results)
    assert calls[-1][1] is False

    calls.clear()
    full_results = run_external_commands(tmp_path, cfg, fast=False)
    assert [res.id for res in full_results] == ["fast-cmd", "full-cmd"]
    assert all(res.status == "pass" for res in full_results)
    assert all(shell_flag is False for _, shell_flag in calls)


def test_run_external_command_uses_spec_timeout_and_override(tmp_path: Path) -> None:
    slow_spec = CommandSpec(
        "slow-spec",
        (sys.executable, "-c", "import time; time.sleep(2.0)"),
        timeout=0.2,
    )
    timed_out = run_external_command(tmp_path, slow_spec)
    assert timed_out.status == "error"
    assert timed_out.findings[0].rule == "command-timeout"

    quick_spec = CommandSpec(
        "override-spec",
        (sys.executable, "-c", "import time; time.sleep(0.35)"),
        timeout=0.05,
    )
    passed = run_external_command(tmp_path, quick_spec, timeout=5.0)
    assert passed.status == "pass"


def test_run_external_command_fail_error_and_env_strip(tmp_path: Path) -> None:
    assert "PYTEST_CURRENT_TEST" in os.environ
    env_ok = run_external_command(
        tmp_path,
        CommandSpec(
            "env-check",
            (
                sys.executable,
                "-c",
                "import os, sys; sys.exit(1 if 'PYTEST_CURRENT_TEST' in os.environ else 0)",
            ),
        ),
    )
    assert env_ok.status == "pass"

    long_line = "x" * 260
    res_fail = run_external_command(
        tmp_path,
        CommandSpec(
            "fail-stderr",
            (
                sys.executable,
                "-c",
                f"import sys; sys.stderr.write('{long_line}\\n'); raise SystemExit(1)",
            ),
        ),
    )
    assert res_fail.status == "fail"
    assert res_fail.findings[0].rule == "command-failed"
    assert len(res_fail.findings[0].message) == 200
    assert res_fail.findings[0].message.endswith("...")

    missing = run_external_command(
        tmp_path,
        CommandSpec("missing", ("definitely_missing_goat_tool_xyz_123",)),
    )
    assert missing.status == "error"
    assert missing.findings[0].rule == "missing-tool"

    bad_exit = run_external_command(
        tmp_path,
        CommandSpec("bad-exit", (sys.executable, "-c", "raise SystemExit(3)")),
    )
    assert bad_exit.status == "error"
    assert bad_exit.findings[0].rule == "command-error"


def test_run_external_command_propagates_venv_env_from_linked_worktree(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ext = ".cmd" if os.name == "nt" else ""
    main_repo = tmp_path / "main"
    venv_dir = main_repo / ".venv"
    venv_bin = venv_dir / ("Scripts" if os.name == "nt" else "bin")
    venv_bin.mkdir(parents=True)
    tool_path = venv_bin / f"vtool{ext}"
    tool_path.write_text("echo ok\n", encoding="utf-8")
    if os.name != "nt":
        tool_path.chmod(0o755)

    wt_gitdir = main_repo / ".git" / "worktrees" / "wt1"
    wt_gitdir.mkdir(parents=True)
    (wt_gitdir / "commondir").write_text("../..\n", encoding="utf-8")
    wt_root = tmp_path / "wt1"
    wt_root.mkdir()
    (wt_root / ".git").write_text(f"gitdir: {wt_gitdir}\n", encoding="utf-8")

    captured: list[dict[str, str]] = []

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
            del cmd, cwd, shell, stdin, stdout, stderr, text, encoding, errors
            del creationflags, start_new_session
            captured.append(dict(env))
            self.pid = 12345
            self.returncode = 0

        def communicate(self, timeout: float | None = None) -> tuple[str, str]:
            del timeout
            return ("", "")

        def kill(self) -> None:
            pass

    empty_bin = tmp_path / "empty_bin"
    empty_bin.mkdir()
    monkeypatch.setattr(sys, "executable", str(empty_bin / "python"))
    monkeypatch.setenv("PATH", "")
    monkeypatch.delenv("VIRTUAL_ENV", raising=False)
    monkeypatch.setattr(subprocess, "Popen", SpyPopen)

    result = run_external_command(wt_root, CommandSpec("vtool", ("vtool",)))
    assert result.status == "pass"
    assert len(captured) == 1
    assert Path(captured[0]["VIRTUAL_ENV"]).resolve() == venv_dir.resolve()
    first_path = captured[0]["PATH"].split(os.pathsep, 1)[0]
    assert Path(first_path).resolve() == venv_bin.resolve()
