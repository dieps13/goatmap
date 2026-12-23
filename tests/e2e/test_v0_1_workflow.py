"""End-to-end v0.1 workflow test on an isolated temporary repository."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from vibe.core import resolve_executable


def _vibe_executable() -> Path:
    name = "vibe.exe" if os.name == "nt" else "vibe"
    candidate = Path(sys.executable).parent / name
    assert candidate.is_file(), f"Expected installed CLI at {candidate}"
    return candidate


def _run(
    cmd: list[str],
    *,
    cwd: Path,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=cwd,
        env=env,
        shell=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
        stdin=subprocess.DEVNULL,
    )


def _git(
    repo_dir: Path,
    *args: str,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    proc = _run(["git", *args], cwd=repo_dir, env=env)
    assert proc.returncode == 0, f"git {' '.join(args)} failed: {proc.stderr or proc.stdout}"
    return proc


def _write_lf(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.replace("\r\n", "\n"), encoding="utf-8", newline="\n")


def _find_sh() -> Path | None:
    found = resolve_executable("sh")
    if found is not None:
        return Path(found)
    if os.name == "nt":
        git_sh = Path(r"C:\Program Files\Git\bin\sh.exe")
        if git_sh.is_file():
            return git_sh
    return None


def _scaffold_sample_python_repo(repo_dir: Path) -> None:
    _write_lf(
        repo_dir / "pyproject.toml",
        "\n".join(
            [
                "[project]",
                'name = "sample-app"',
                'version = "0.1.0"',
                'requires-python = ">=3.11"',
                "",
                "[tool.ruff]",
                "line-length = 100",
                'target-version = "py311"',
                "",
                "[tool.ruff.lint]",
                'select = ["E", "F", "I", "UP", "B"]',
                "",
                "[tool.pyright]",
                'pythonVersion = "3.11"',
                'typeCheckingMode = "strict"',
                'include = ["src", "tests"]',
                'extraPaths = ["src"]',
                "",
                "[tool.pytest.ini_options]",
                'testpaths = ["tests"]',
                'pythonpath = ["src"]',
                "",
            ]
        ),
    )
    _write_lf(
        repo_dir / "tach.toml",
        "\n".join(
            [
                'source_roots = ["src"]',
                "exact = true",
                "forbid_circular_dependencies = true",
                "",
                "[[modules]]",
                'path = "app.core"',
                "depends_on = []",
                "",
                "[[modules]]",
                'path = "app.ui"',
                'depends_on = ["app.core"]',
                "",
            ]
        ),
    )
    _write_lf(repo_dir / "src" / "app" / "__init__.py", '"""Sample app package."""\n')
    _write_lf(
        repo_dir / "src" / "app" / "core.py",
        "\n".join(
            [
                '"""Core domain helper."""',
                "",
                "",
                "def greet(name: str) -> str:",
                '    """Return a greeting string."""',
                '    return f"hello {name}"',
                "",
            ]
        ),
    )
    _write_lf(
        repo_dir / "src" / "app" / "ui.py",
        "\n".join(
            [
                '"""Presentation wrapper depending on app.core."""',
                "",
                "from app.core import greet",
                "",
                "",
                "def render(name: str) -> str:",
                '    """Render a greeting for display."""',
                "    return greet(name).upper()",
                "",
            ]
        ),
    )
    _write_lf(
        repo_dir / "tests" / "test_app.py",
        "\n".join(
            [
                '"""Smoke tests for sample app."""',
                "",
                "from app.core import greet",
                "from app.ui import render",
                "",
                "",
                "def test_greet_and_render() -> None:",
                '    assert greet("world") == "hello world"',
                '    assert render("world") == "HELLO WORLD"',
                "",
            ]
        ),
    )
    _write_lf(
        repo_dir / "vibe.toml",
        "\n".join(
            [
                "version = 1",
                "",
                "[repo]",
                "router_max_lines = 200",
                "router_max_bytes = 20000",
                "",
                "[paths]",
                'routers = ["AGENTS.md"]',
                'decisions_dir = "docs/decisions"',
                'specs_dir = "docs/specs"',
                'rfcs_dir = "docs/rfcs"',
                "",
                "[gates]",
                'enabled = ["doc-check", "safety-scan", "floor-guard", "config-protection", '
                '"custom-checks"]',
                'protected_configs = ["vibe.toml", ".githooks/*", "tach.toml", "pyproject.toml"]',
                "floor_patterns = []",
                "",
                "[commands]",
                "fast = [",
                '  { id = "ruff", cmd = ["ruff", "check", "."] },',
                '  { id = "tach", cmd = ["tach", "check"] },',
                "]",
                "full = [",
                '  { id = "pyright", cmd = ["pyright"] },',
                '  { id = "pytest", cmd = ["pytest", "-q"] },',
                "]",
                "",
            ]
        ),
    )


def test_v0_1_end_to_end_workflow(tmp_path: Path) -> None:
    vibe_bin = _vibe_executable()
    _git(tmp_path, "init")
    _git(tmp_path, "config", "user.name", "Vibe Test")
    _git(tmp_path, "config", "user.email", "vibe-test@example.invalid")

    init_proc = _run([str(vibe_bin), "init", "--install-hooks"], cwd=tmp_path)
    assert init_proc.returncode == 0, init_proc.stdout + init_proc.stderr
    assert (tmp_path / "AGENTS.md").is_file()
    assert (tmp_path / "vibe.toml").is_file()
    assert (tmp_path / ".vibe" / ".gitignore").is_file()
    assert (tmp_path / ".vibe" / "manifest.json").is_file()
    assert (tmp_path / ".githooks" / "pre-commit").is_file()
    assert _git(tmp_path, "config", "--get", "core.hooksPath").stdout.strip() == ".githooks"

    _scaffold_sample_python_repo(tmp_path)
    _git(tmp_path, "add", ".")
    hook_env = dict(os.environ)
    hook_env["PATH"] = str(vibe_bin.parent) + os.pathsep + hook_env.get("PATH", "")
    _git(tmp_path, "commit", "-m", "chore: baseline sample repository", env=hook_env)

    doctor_proc = _run([str(vibe_bin), "doctor"], cwd=tmp_path)
    assert doctor_proc.returncode == 0, doctor_proc.stdout + doctor_proc.stderr
    assert "SUMMARY: PASS" in doctor_proc.stdout

    full_clean = _run([str(vibe_bin), "check", "--stage", "full"], cwd=tmp_path)
    assert full_clean.returncode == 0, full_clean.stdout + full_clean.stderr
    assert "SUMMARY: PASS (9 passed, 0 failed, 0 errors)" in full_clean.stdout

    core_path = tmp_path / "src" / "app" / "core.py"
    clean_core = core_path.read_text(encoding="utf-8")
    suppression = "#" + " " + "no" + "qa"
    sentinel = "raw_line_sentinel_9f3c"
    broken_core = "\n".join(
        [
            '"""Core domain helper with intentional violations."""',
            "",
            "from app.ui import render",
            "",
            "",
            "def greet(name: str) -> str:",
            '    """Return a greeting string."""',
            f'    marker = "{sentinel}"  {suppression}',
            '    return render(name) + marker',
            "",
        ]
    )
    _write_lf(core_path, broken_core)

    fast_fail = _run(
        [str(vibe_bin), "check", "--stage", "fast", "--json", "--non-interactive"],
        cwd=tmp_path,
    )
    assert fast_fail.returncode == 1, fast_fail.stdout + fast_fail.stderr
    assert fast_fail.stdout.isascii()
    assert sentinel not in fast_fail.stdout
    assert sentinel not in fast_fail.stderr
    payload = json.loads(fast_fail.stdout.strip())
    statuses = {gate["id"]: gate["status"] for gate in payload["gates"]}
    assert statuses["floor-guard"] == "fail"
    assert statuses["tach"] == "fail"

    _write_lf(core_path, clean_core)
    full_fixed = _run([str(vibe_bin), "check", "--stage", "full"], cwd=tmp_path)
    assert full_fixed.returncode == 0, full_fixed.stdout + full_fixed.stderr
    assert "SUMMARY: PASS (9 passed, 0 failed, 0 errors)" in full_fixed.stdout


def test_pre_commit_hook_prefers_venv_over_path(tmp_path: Path) -> None:
    sh_bin = _find_sh()
    if sh_bin is None:
        pytest.skip("POSIX sh not available")

    vibe_bin = _vibe_executable()
    _git(tmp_path, "init")
    init_proc = _run([str(vibe_bin), "init", "--install-hooks"], cwd=tmp_path)
    assert init_proc.returncode == 0, init_proc.stdout + init_proc.stderr

    decoy_dir = tmp_path / "decoy_bin"
    _write_lf(
        decoy_dir / "vibe",
        "\n".join(
            [
                "#!/usr/bin/env sh",
                'echo "DECOY_CALLED"',
                "exit 42",
                "",
            ]
        ),
    )
    (decoy_dir / "vibe").chmod(0o755)

    local_bin_vibe = tmp_path / ".venv" / "bin" / "vibe"
    _write_lf(
        local_bin_vibe,
        "\n".join(
            [
                "#!/usr/bin/env sh",
                'echo "VENV_CALLED:$*"',
                "exit 0",
                "",
            ]
        ),
    )
    local_bin_vibe.chmod(0o755)

    env = dict(os.environ)
    env.pop("VIBE_ALLOW_CONFIG_CHANGE", None)
    env["PATH"] = str(decoy_dir) + os.pathsep + env.get("PATH", "")
    proc = _run([str(sh_bin), ".githooks/pre-commit"], cwd=tmp_path, env=env)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "VENV_CALLED:check --stage fast\n" in proc.stdout
    assert "--allow-config-change" not in proc.stdout
    assert "DECOY_CALLED" not in proc.stdout

    env_zero = dict(env)
    env_zero["VIBE_ALLOW_CONFIG_CHANGE"] = "0"
    proc_zero = _run([str(sh_bin), ".githooks/pre-commit"], cwd=tmp_path, env=env_zero)
    assert proc_zero.returncode == 0, proc_zero.stdout + proc_zero.stderr
    assert "VENV_CALLED:check --stage fast\n" in proc_zero.stdout
    assert "--allow-config-change" not in proc_zero.stdout
    assert "DECOY_CALLED" not in proc_zero.stdout

    env_allow = dict(env)
    env_allow["VIBE_ALLOW_CONFIG_CHANGE"] = "1"
    proc_allow = _run([str(sh_bin), ".githooks/pre-commit"], cwd=tmp_path, env=env_allow)
    assert proc_allow.returncode == 0, proc_allow.stdout + proc_allow.stderr
    assert "VENV_CALLED:check --stage fast --allow-config-change\n" in proc_allow.stdout
    assert "DECOY_CALLED" not in proc_allow.stdout


def test_pre_commit_hook_allow_config_change_still_enforces_other_gates(
    tmp_path: Path,
) -> None:
    sh_bin = _find_sh()
    if sh_bin is None:
        pytest.skip("POSIX sh not available")

    vibe_bin = _vibe_executable()
    _git(tmp_path, "init")
    _git(tmp_path, "config", "user.name", "Test User")
    _git(tmp_path, "config", "user.email", "test@example.com")

    env = dict(os.environ)
    env.pop("VIBE_ALLOW_CONFIG_CHANGE", None)
    env["PATH"] = str(vibe_bin.parent) + os.pathsep + env.get("PATH", "")

    init_proc = _run([str(vibe_bin), "init", "--install-hooks"], cwd=tmp_path, env=env)
    assert init_proc.returncode == 0, init_proc.stdout + init_proc.stderr
    _git(tmp_path, "add", "-A", env=env)
    _git(tmp_path, "commit", "-m", "chore: baseline", env=env)

    config_path = tmp_path / "vibe.toml"
    config_text = config_path.read_text(encoding="utf-8")
    _write_lf(config_path, config_text + "# approved edit\n")

    blocked_unset = _run([str(sh_bin), ".githooks/pre-commit"], cwd=tmp_path, env=env)
    assert blocked_unset.returncode == 1, blocked_unset.stdout + blocked_unset.stderr
    assert "protected-config-changed" in blocked_unset.stdout

    env_zero = dict(env)
    env_zero["VIBE_ALLOW_CONFIG_CHANGE"] = "0"
    blocked_zero = _run([str(sh_bin), ".githooks/pre-commit"], cwd=tmp_path, env=env_zero)
    assert blocked_zero.returncode == 1, blocked_zero.stdout + blocked_zero.stderr
    assert "protected-config-changed" in blocked_zero.stdout

    env_allow = dict(env)
    env_allow["VIBE_ALLOW_CONFIG_CHANGE"] = "1"
    allowed = _run([str(sh_bin), ".githooks/pre-commit"], cwd=tmp_path, env=env_allow)
    assert allowed.returncode == 0, allowed.stdout + allowed.stderr
    assert "SUMMARY: PASS" in allowed.stdout

    _write_lf(tmp_path / "README.md", "[Broken](missing.md)\n")
    still_fails = _run([str(sh_bin), ".githooks/pre-commit"], cwd=tmp_path, env=env_allow)
    assert still_fails.returncode == 1, still_fails.stdout + still_fails.stderr
    assert "[PASS] config-protection" in still_fails.stdout
    assert "[FAIL] doc-check" in still_fails.stdout
