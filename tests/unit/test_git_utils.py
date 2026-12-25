"""Unit tests for goatmap.core.git_utils git helpers."""

import subprocess
from pathlib import Path

import pytest

from goatmap.core import (
    GitError,
    commit_exists,
    get_current_branch,
    get_diff_name_status,
    get_dirty_count,
    get_hooks_path,
    get_recent_commits,
    has_head_commit,
    is_git_repo,
    list_repo_files,
    list_untracked_files,
    run_git,
    set_hooks_path,
    validate_git_ref,
)


def _init_repo_with_user(repo_root: Path) -> None:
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


def test_git_repo_and_hooks_path(tmp_path: Path) -> None:
    assert is_git_repo(tmp_path) is False
    subprocess.run(["git", "init"], cwd=tmp_path, shell=False, check=True, capture_output=True)
    assert is_git_repo(tmp_path) is True
    assert get_hooks_path(tmp_path) is None
    set_hooks_path(tmp_path, ".githooks")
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


def test_run_git_disables_stdin_and_terminal_prompts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    captured: list[dict[str, object]] = []

    def fake_run(*_args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
        captured.append(dict(kwargs))
        return subprocess.CompletedProcess(args=["git"], returncode=0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    run_git(tmp_path, ["status"])
    assert len(captured) == 1
    assert captured[0]["shell"] is False
    assert captured[0]["stdin"] is subprocess.DEVNULL
    env = captured[0]["env"]
    assert isinstance(env, dict)
    assert env["GIT_TERMINAL_PROMPT"] == "0"


def test_set_hooks_path_invalid_and_non_git_raise_git_error(tmp_path: Path) -> None:
    for bad_path in ("", "   "):
        with pytest.raises(GitError, match="must not be empty"):
            set_hooks_path(tmp_path, bad_path)
    with pytest.raises(GitError, match="Failed to set git core.hooksPath"):
        set_hooks_path(tmp_path, ".githooks")


def test_commit_exists_and_status_snapshot_helpers(tmp_path: Path) -> None:
    _init_repo_with_user(tmp_path)
    assert get_recent_commits(tmp_path) == []
    assert get_dirty_count(tmp_path) == 0

    (tmp_path / "file.txt").write_text("ok\n", encoding="utf-8")
    assert get_dirty_count(tmp_path) == 1
    subprocess.run(
        ["git", "add", "file.txt"], cwd=tmp_path, shell=False, check=True, capture_output=True
    )
    subprocess.run(
        ["git", "commit", "-m", "feat: initial"],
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
    assert get_dirty_count(tmp_path) == 0
    assert get_current_branch(tmp_path) != ""
    recent = get_recent_commits(tmp_path, limit=3)
    assert len(recent) == 1
    assert "feat: initial" in recent[0]

    # Detached HEAD returns short SHA
    subprocess.run(
        ["git", "checkout", "--detach", "HEAD"],
        cwd=tmp_path,
        shell=False,
        check=True,
        capture_output=True,
    )
    assert get_current_branch(tmp_path) == sha[:7]


def test_list_repo_files_and_diff_helpers(tmp_path: Path) -> None:
    with pytest.raises(GitError):
        list_repo_files(tmp_path)
    with pytest.raises(GitError):
        has_head_commit(tmp_path)
    with pytest.raises(GitError):
        get_diff_name_status(tmp_path)

    _init_repo_with_user(tmp_path)
    assert has_head_commit(tmp_path) is False
    (tmp_path / ".gitignore").write_text("ignored.txt\n", encoding="utf-8")
    (tmp_path / "a.txt").write_text("one\n", encoding="utf-8")
    (tmp_path / "u.txt").write_text("untracked\n", encoding="utf-8")
    subprocess.run(
        ["git", "add", ".gitignore", "a.txt"],
        cwd=tmp_path,
        shell=False,
        check=True,
        capture_output=True,
    )
    assert get_diff_name_status(tmp_path) == [("A", ".gitignore", None), ("A", "a.txt", None)]
    assert list_untracked_files(tmp_path) == ["u.txt"]

    (tmp_path / "b.txt").write_text("two\n", encoding="utf-8")
    (tmp_path / "c.txt").write_text("three\n", encoding="utf-8")
    subprocess.run(
        ["git", "add", "b.txt", "c.txt"],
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

    (tmp_path / "a.txt").write_text("one-updated\n", encoding="utf-8")
    (tmp_path / "b.txt").unlink()
    (tmp_path / "ignored.txt").write_text("skip\n", encoding="utf-8")
    subprocess.run(
        ["git", "mv", "c.txt", "c_renamed.txt"],
        cwd=tmp_path,
        shell=False,
        check=True,
        capture_output=True,
    )
    assert get_dirty_count(tmp_path) == 4
    changes = get_diff_name_status(tmp_path, base=base_sha)
    assert ("M", "a.txt", None) in changes
    assert ("D", "b.txt", None) in changes
    assert ("R", "c_renamed.txt", "c.txt") in changes
    assert "ignored.txt" not in list_repo_files(tmp_path)
    assert "b.txt" not in list_repo_files(tmp_path)
