"""Unit tests for vibe.core.git_utils git helpers."""

import subprocess
from pathlib import Path

import pytest

from vibe.core import (
    GitError,
    commit_exists,
    get_diff_name_status,
    get_hooks_path,
    get_unified_diff,
    has_head_commit,
    is_git_repo,
    list_repo_files,
    list_untracked_files,
    run_git,
    set_hooks_path,
    validate_git_ref,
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


def test_list_repo_files_filters_ignored_and_deleted_entries(tmp_path: Path) -> None:
    with pytest.raises(GitError, match="Failed to list repository files"):
        list_repo_files(tmp_path)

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
    (tmp_path / ".gitignore").write_text("ignored.txt\n", encoding="utf-8")
    (tmp_path / "keep.txt").write_text("keep\n", encoding="utf-8")
    (tmp_path / "deleted.txt").write_text("gone\n", encoding="utf-8")
    subprocess.run(
        ["git", "add", ".gitignore", "keep.txt", "deleted.txt"],
        cwd=tmp_path,
        shell=False,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "commit", "-m", "initial"],
        cwd=tmp_path,
        shell=False,
        check=True,
        capture_output=True,
    )

    (tmp_path / "deleted.txt").unlink()
    (tmp_path / "ignored.txt").write_text("skip\n", encoding="utf-8")
    (tmp_path / "untracked.txt").write_text("new\n", encoding="utf-8")
    (tmp_path / ".env").write_text("LOCAL=1\n", encoding="utf-8")

    assert list_repo_files(tmp_path) == [
        ".env",
        ".gitignore",
        "keep.txt",
        "untracked.txt",
    ]


def test_git_diff_helpers_unborn_head_and_invalid_refs(tmp_path: Path) -> None:
    with pytest.raises(GitError):
        has_head_commit(tmp_path)
    with pytest.raises(GitError):
        get_diff_name_status(tmp_path)
    with pytest.raises(GitError):
        get_unified_diff(tmp_path)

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

    # Unborn HEAD
    assert has_head_commit(tmp_path) is False
    (tmp_path / "a.txt").write_text("one\n", encoding="utf-8")
    (tmp_path / "u.txt").write_text("untracked\n", encoding="utf-8")
    subprocess.run(
        ["git", "add", "a.txt"], cwd=tmp_path, shell=False, check=True, capture_output=True
    )
    assert get_diff_name_status(tmp_path) == [("A", "a.txt", None)]
    assert "+one" in get_unified_diff(tmp_path)
    assert list_untracked_files(tmp_path) == ["u.txt"]

    # Commit HEAD and test modify / delete / rename / --base validation
    (tmp_path / "b.txt").write_text("two\n", encoding="utf-8")
    (tmp_path / "c.txt").write_text("three\n", encoding="utf-8")
    subprocess.run(
        ["git", "add", "a.txt", "b.txt", "c.txt"],
        cwd=tmp_path,
        shell=False,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "commit", "-m", "base"],
        cwd=tmp_path,
        shell=False,
        check=True,
        capture_output=True,
    )
    base_sha = run_git(tmp_path, ["rev-parse", "--short", "HEAD"]).stdout.strip()
    assert has_head_commit(tmp_path) is True
    validate_git_ref(tmp_path, base_sha)

    for bad_ref in ("", "-h", "nonexistent-ref-xyz"):
        with pytest.raises(GitError):
            validate_git_ref(tmp_path, bad_ref)
        with pytest.raises(GitError):
            get_diff_name_status(tmp_path, base=bad_ref)
        with pytest.raises(GitError):
            get_unified_diff(tmp_path, base=bad_ref)

    (tmp_path / "a.txt").write_text("one-updated\n", encoding="utf-8")
    (tmp_path / "b.txt").unlink()
    subprocess.run(
        ["git", "mv", "c.txt", "c_renamed.txt"],
        cwd=tmp_path,
        shell=False,
        check=True,
        capture_output=True,
    )

    changes = get_diff_name_status(tmp_path, base=base_sha)
    assert ("M", "a.txt", None) in changes
    assert ("D", "b.txt", None) in changes
    assert ("R", "c_renamed.txt", "c.txt") in changes
    diff_text = get_unified_diff(tmp_path, base=base_sha)
    assert "+one-updated" in diff_text
    assert "-one" in diff_text
