"""Unit tests for vibe.core.git_utils read-only git helpers."""

import subprocess
from pathlib import Path

import pytest

from vibe.core import GitError, get_hooks_path, is_git_repo, run_git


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
