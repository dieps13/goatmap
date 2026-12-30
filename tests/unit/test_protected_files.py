"""Unit tests for baa.gates.protected_files."""

import subprocess
from pathlib import Path

from baa.core import (
    BaaConfig,
    BudgetsConfig,
    CampConfig,
    CommandsConfig,
    DagConfig,
    ProtectedConfig,
)
from baa.gates.protected_files import run_protected_files


def _cfg(files: tuple[str, ...] | None = None) -> BaaConfig:
    protected = ProtectedConfig(files=files) if files is not None else ProtectedConfig()
    return BaaConfig(
        version=2,
        budgets=BudgetsConfig(),
        dag=DagConfig(),
        protected=protected,
        camp=CampConfig(),
        commands=CommandsConfig(),
    )


def _init_committed_repo(repo_root: Path) -> None:
    subprocess.run(["git", "init"], cwd=repo_root, shell=False, check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"],
        cwd=repo_root,
        shell=False,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "Test User"],
        cwd=repo_root,
        shell=False,
        check=True,
        capture_output=True,
    )
    (repo_root / "goat").mkdir(parents=True, exist_ok=True)
    (repo_root / ".githooks").mkdir(parents=True, exist_ok=True)
    (repo_root / "goat" / "config.toml").write_text("version = 2\n", encoding="utf-8")
    (repo_root / "goat" / "LAWS.md").write_text("# Rules\n", encoding="utf-8")
    (repo_root / ".githooks" / "pre-commit").write_text("#!/usr/bin/env sh\n", encoding="utf-8")
    (repo_root / "app.py").write_text("x = 1\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo_root, shell=False, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "initial"],
        cwd=repo_root,
        shell=False,
        check=True,
        capture_output=True,
    )


def test_protected_files_pass_fail_allow_and_error(tmp_path: Path) -> None:
    non_git = run_protected_files(tmp_path, _cfg())
    assert non_git.status == "error"
    assert non_git.findings[0].rule == "protected-files-error"

    repo = tmp_path / "repo"
    repo.mkdir()
    _init_committed_repo(repo)
    assert run_protected_files(repo, _cfg()).status == "pass"

    (repo / "app.py").write_text("x = 2\n", encoding="utf-8")
    assert run_protected_files(repo, _cfg()).status == "pass"

    (repo / "goat" / "LAWS.md").write_text("# Changed\n", encoding="utf-8")
    (repo / ".githooks" / "pre-commit").unlink()
    default_failed = run_protected_files(repo, _cfg())
    assert default_failed.id == "protected-files"
    assert default_failed.status == "fail"
    assert {f.path for f in default_failed.findings} == {"goat/LAWS.md"}

    failed = run_protected_files(
        repo, _cfg(files=("goat/config.toml", "goat/LAWS.md", ".githooks/*"))
    )
    assert failed.id == "protected-files"
    assert failed.status == "fail"
    assert {f.path for f in failed.findings} == {"goat/LAWS.md", ".githooks/pre-commit"}
    assert all(f.rule == "protected-file-changed" for f in failed.findings)

    allowed = run_protected_files(repo, _cfg(), allow_protected=True)
    assert allowed.status == "pass"


def test_protected_files_base_checks_branch_commits_without_main_noise(
    tmp_path: Path,
) -> None:
    repo = tmp_path / "pr_repo"
    repo.mkdir()
    _init_committed_repo(repo)
    subprocess.run(
        ["git", "checkout", "-B", "main"],
        cwd=repo,
        shell=False,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "checkout", "-b", "feat/clean"],
        cwd=repo,
        shell=False,
        check=True,
        capture_output=True,
    )
    (repo / "app.py").write_text("x = 2\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, shell=False, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "feat: clean edit"],
        cwd=repo,
        shell=False,
        check=True,
        capture_output=True,
    )
    # Advance main with a protected-file commit from another branch/merge.
    subprocess.run(
        ["git", "checkout", "main"],
        cwd=repo,
        shell=False,
        check=True,
        capture_output=True,
    )
    (repo / "goat" / "LAWS.md").write_text("# Main update\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, shell=False, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "docs: main laws update"],
        cwd=repo,
        shell=False,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "checkout", "feat/clean"],
        cwd=repo,
        shell=False,
        check=True,
        capture_output=True,
    )
    assert run_protected_files(repo, _cfg(), base="main").status == "pass"

    # Committed protected-file edit on feature branch passes without base, fails with base.
    (repo / "goat" / "LAWS.md").write_text("# Branch edit\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, shell=False, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "docs: branch laws edit"],
        cwd=repo,
        shell=False,
        check=True,
        capture_output=True,
    )
    assert run_protected_files(repo, _cfg()).status == "pass"
    failed = run_protected_files(repo, _cfg(), base="main")
    assert failed.status == "fail"
    assert failed.findings[0].path == "goat/LAWS.md"
    assert failed.findings[0].rule == "protected-file-changed"
