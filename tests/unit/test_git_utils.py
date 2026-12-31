"""Unit tests for baa.core.git_utils git helpers."""

import shutil
import subprocess
from pathlib import Path

import pytest

from baa.core import (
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
    list_worktrees,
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
    assert env["GIT_OPTIONAL_LOCKS"] == "0"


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
    assert "u.txt" in list_repo_files(tmp_path)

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


def test_get_diff_name_status_uses_merge_base_and_list_worktrees(tmp_path: Path) -> None:
    assert list_worktrees(tmp_path) == []
    repo = tmp_path / "repo"
    repo.mkdir()
    _init_repo_with_user(repo)
    subprocess.run(
        ["git", "checkout", "-B", "main"],
        cwd=repo,
        shell=False,
        check=True,
        capture_output=True,
    )
    (repo / "base.txt").write_text("base\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, shell=False, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "base"],
        cwd=repo,
        shell=False,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "checkout", "-b", "feat/work"],
        cwd=repo,
        shell=False,
        check=True,
        capture_output=True,
    )
    (repo / "feat.txt").write_text("feat\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, shell=False, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "feat"],
        cwd=repo,
        shell=False,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "checkout", "main"],
        cwd=repo,
        shell=False,
        check=True,
        capture_output=True,
    )
    (repo / "main_only.txt").write_text("other\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, shell=False, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "main advance"],
        cwd=repo,
        shell=False,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "checkout", "feat/work"],
        cwd=repo,
        shell=False,
        check=True,
        capture_output=True,
    )

    changes = get_diff_name_status(repo, base="main")
    paths = {path for _status, path, _old in changes}
    assert paths == {"feat.txt"}

    wt_dir = tmp_path / "wt-side"
    subprocess.run(
        ["git", "worktree", "add", "-b", "feat/wt", str(wt_dir), "main"],
        cwd=repo,
        shell=False,
        check=True,
        capture_output=True,
    )
    worktrees = list_worktrees(repo)
    assert len(worktrees) == 2
    wt_by_branch = {str(item["branch"]): item for item in worktrees}
    assert wt_by_branch["feat/work"]["path"] == repo.resolve().as_posix()
    assert wt_by_branch["feat/work"]["current"] is True
    assert wt_by_branch["feat/work"]["locked"] is False
    assert wt_by_branch["feat/work"]["prunable"] is False
    assert wt_by_branch["feat/wt"]["path"] == wt_dir.resolve().as_posix()
    assert wt_by_branch["feat/wt"]["current"] is False
    assert wt_by_branch["feat/wt"]["locked"] is False
    assert wt_by_branch["feat/wt"]["prunable"] is False

    subprocess.run(
        ["git", "worktree", "lock", str(wt_dir)],
        cwd=repo,
        shell=False,
        check=True,
        capture_output=True,
    )
    locked_by_branch = {str(item["branch"]): item for item in list_worktrees(repo)}
    assert locked_by_branch["feat/wt"]["locked"] is True

    subprocess.run(
        ["git", "worktree", "unlock", str(wt_dir)],
        cwd=repo,
        shell=False,
        check=True,
        capture_output=True,
    )
    shutil.rmtree(wt_dir)
    prunable_by_branch = {str(item["branch"]): item for item in list_worktrees(repo)}
    assert prunable_by_branch["feat/wt"]["prunable"] is True
