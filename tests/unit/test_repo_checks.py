"""Unit tests for self-hosted checks under goat/tools/checks/."""

import importlib.util
import subprocess
from pathlib import Path
from types import ModuleType

REPO_ROOT = Path(__file__).resolve().parents[2]
CHECK_SCRIPT = REPO_ROOT / "goat" / "tools" / "checks" / "03_cli_docs_and_hooks.py"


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
                "gmap doctor",
                "gmap memory add",
                "gmap bogus",
                "gmap check --fast && gmap chained-bogus",
                "gmap check --stage fast",
                "gmap check --gate safety",
                "gmap status --bad-flag",
                "```",
                "",
            ]
        ),
        encoding="utf-8",
    )
    website_bad = tmp_path / "website" / "guide" / "bad.md"
    website_bad.parent.mkdir(parents=True)
    website_bad.write_text("Run `gmap check --bad-flag` now.\n", encoding="utf-8")

    # Ignored website directories must not trigger drift errors.
    for ignored in ("node_modules", ".vitepress"):
        ignored_doc = tmp_path / "website" / ignored / "skip.md"
        ignored_doc.parent.mkdir(parents=True)
        ignored_doc.write_text("Run `gmap doctor`.\n", encoding="utf-8")

    errors = module.check_docs_cli_drift(tmp_path)
    joined = "\n".join(errors)
    assert "unknown gmap subcommand 'doctor'" in joined
    assert "unknown gmap subcommand 'memory'" in joined
    assert "unknown gmap subcommand 'bogus'" in joined
    assert "unknown gmap subcommand 'chained-bogus'" in joined
    assert "unknown flag '--stage' for gmap check" in joined
    assert "unknown flag '--gate' for gmap check" in joined
    assert "unknown flag '--bad-flag' for gmap status" in joined
    assert "website/guide/bad.md:1: unknown flag '--bad-flag' for gmap check" in joined
    assert "node_modules" not in joined
    assert ".vitepress" not in joined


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
