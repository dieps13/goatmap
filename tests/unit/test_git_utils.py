"""Unit tests for vibe.core.git_utils git helpers."""

import subprocess
from pathlib import Path

import pytest

from vibe.core import (
    GitError,
    commit_exists,
    get_hooks_path,
    is_git_repo,
    run_git,
    set_hooks_path,
)


def test_git_repo_and_hooks_path(tmp_path: Path) -> None:
    assert is_git_repo(tmp_path) is False

    subprocess.run(["git", "init"], cwd=tmp_path, shell=False, check=True, capture_output=True)
    assert is_git_repo(tmp_path) is True
    assert get_hooks_path(tmp_path) is None

    subprocess.run(
        ["git", "config", "core.hooksPath", ".githooks"],
        cwd=tmp_path,
        shell=False,
        check=True,
        capture_output=True,
    )
    assert get_hooks_path(tmp_path) == ".githooks"


def test_git_missing_executable_and_timeout_raise_git_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def raise_missing(*_args: object, **_kwargs: object) -> object:
        raise FileNotFoundError("git not found")

    monkeypatch.setattr(subprocess, "run", raise_missing)
    with pytest.raises(GitError, match="git executable not found"):
        run_git(tmp_path, ["status"])

    def raise_timeout(*_args: object, **_kwargs: object) -> object:
        raise subprocess.TimeoutExpired(cmd=["git", "status"], timeout=1.0)

    monkeypatch.setattr(subprocess, "run", raise_timeout)
    with pytest.raises(GitError, match="timed out"):
        run_git(tmp_path, ["status"], timeout=1.0)


def test_set_hooks_path_round_trip(tmp_path: Path) -> None:
    subprocess.run(["git", "init"], cwd=tmp_path, shell=False, check=True, capture_output=True)
    set_hooks_path(tmp_path, ".githooks")
    assert get_hooks_path(tmp_path) == ".githooks"


def test_set_hooks_path_invalid_and_non_git_raise_git_error(tmp_path: Path) -> None:
    for bad_path in ("", "   "):
        with pytest.raises(GitError, match="must not be empty"):
            set_hooks_path(tmp_path, bad_path)

    with pytest.raises(GitError, match="Failed to set git core.hooksPath"):
        set_hooks_path(tmp_path, ".githooks")


def test_commit_exists_checks_valid_missing_and_flag_like_refs(tmp_path: Path) -> None:
    subprocess.run(["git", "init"], cwd=tmp_path, shell=False, check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"],
        cwd=tmp_path,
        shell=False,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "Test User"],
        cwd=tmp_path,
        shell=False,
        check=True,
        capture_output=True,
    )
    (tmp_path / "file.txt").write_text("ok\n", encoding="utf-8")
    subprocess.run(
        ["git", "add", "file.txt"], cwd=tmp_path, shell=False, check=True, capture_output=True
    )
    subprocess.run(
        ["git", "commit", "-m", "initial"],
        cwd=tmp_path,
        shell=False,
        check=True,
        capture_output=True,
    )
    sha = run_git(tmp_path, ["rev-parse", "--short", "HEAD"]).stdout.strip()

    assert commit_exists(tmp_path, sha) is True
    assert commit_exists(tmp_path, "deadbeef") is False
    assert commit_exists(tmp_path, "") is False
    assert commit_exists(tmp_path, "-h") is False
