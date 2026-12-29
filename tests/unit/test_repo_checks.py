"""Unit tests for self-hosted checks under goat/gear/."""

import importlib.util
import subprocess
from pathlib import Path
from types import ModuleType

REPO_ROOT = Path(__file__).resolve().parents[2]
CHECK_SCRIPT = REPO_ROOT / "goat" / "gear" / "03_cli_docs_and_hooks.py"


def _load_check_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location("goatmap_repo_check_03", CHECK_SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_repo_docs_and_hook_mode_pass() -> None:
    module = _load_check_module()
    assert module.check_docs_cli_drift(REPO_ROOT) == []
    assert module.check_pre_commit_exec_mode(REPO_ROOT) == []


def test_docs_cli_drift_catches_unknown_subcommands_and_flags(tmp_path: Path) -> None:
    module = _load_check_module()
    readme = tmp_path / "README.md"
    readme.write_text(
        "\n".join(
            [
                "# Sample",
                "",
                "```sh",
                "baa doctor",
                "baa memory add",
                "baa bogus",
                "baa check --fast && baa chained-bogus",
                "baa check --stage fast",
                "baa check --gate safety",
                "baa status --bad-flag",
                "```",
                "",
            ]
        ),
        encoding="utf-8",
    )

    errors = module.check_docs_cli_drift(tmp_path)
    joined = "\n".join(errors)
    assert "unknown baa subcommand 'doctor'" in joined
    assert "unknown baa subcommand 'memory'" in joined
    assert "unknown baa subcommand 'bogus'" in joined
    assert "unknown baa subcommand 'chained-bogus'" in joined
    assert "unknown flag '--stage' for baa check" in joined
    assert "unknown flag '--gate' for baa check" in joined
    assert "unknown flag '--bad-flag' for baa status" in joined


def test_pre_commit_exec_mode_flags_non_git_and_100644(tmp_path: Path) -> None:
    module = _load_check_module()
    non_git_errors = module.check_pre_commit_exec_mode(tmp_path)
    assert non_git_errors
    assert "git ls-files failed" in non_git_errors[0]

    git_repo = tmp_path / "repo"
    hook = git_repo / ".githooks" / "pre-commit"
    hook.parent.mkdir(parents=True)
    hook.write_text("#!/usr/bin/env sh\nexit 0\n", encoding="utf-8")

    init_proc = subprocess.run(
        ["git", "init"],
        cwd=git_repo,
        shell=False,
        capture_output=True,
        text=True,
        check=False,
    )
    assert init_proc.returncode == 0
    add_proc = subprocess.run(
        ["git", "add", ".githooks/pre-commit"],
        cwd=git_repo,
        shell=False,
        capture_output=True,
        text=True,
        check=False,
    )
    assert add_proc.returncode == 0
    chmod_proc = subprocess.run(
        ["git", "update-index", "--chmod=-x", ".githooks/pre-commit"],
        cwd=git_repo,
        shell=False,
        capture_output=True,
        text=True,
        check=False,
    )
    assert chmod_proc.returncode == 0

    mode_errors = module.check_pre_commit_exec_mode(git_repo)
    assert len(mode_errors) == 1
    assert "100644" in mode_errors[0]


def test_docs_cli_drift_scans_core_specs_and_commands_reference(tmp_path: Path) -> None:
    module = _load_check_module()
    spec_file = tmp_path / "goat" / "map" / "specs" / "features" / "core" / "init-scaffold.md"
    spec_file.parent.mkdir(parents=True, exist_ok=True)
    spec_file.write_text("Use `baa init --nope-flag`.\n", encoding="utf-8")

    cmd_ref = tmp_path / "skills" / "goat-trail" / "references" / "commands.md"
    cmd_ref.parent.mkdir(parents=True, exist_ok=True)
    cmd_ref.write_text("Run `baa check --bogus-flag`.\n", encoding="utf-8")

    errors = module.check_docs_cli_drift(tmp_path)
    joined = "\n".join(errors)
    assert "goat/map/specs/features/core/init-scaffold.md:1: unknown flag '--nope-flag'" in joined
    assert "skills/goat-trail/references/commands.md:1: unknown flag '--bogus-flag'" in joined
