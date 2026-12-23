"""Unit tests for vibe.core.worktree."""

import os
import subprocess
from collections.abc import Sequence
from pathlib import Path

import pytest

from vibe.core.git_utils import run_git
from vibe.core.models import GitError
from vibe.core.worktree import (
    build_review_package,
    check_worktree_cleanup,
    detect_worktree_state,
    evaluate_worktree_guard,
    is_harness_owned_path,
    list_worktrees,
)


def _git_env() -> dict[str, str]:
    env = dict(os.environ)
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    env["GIT_CONFIG_GLOBAL"] = os.devnull
    return env


def _git(cwd: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=cwd,
        env=_git_env(),
        shell=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
    )
    return proc.stdout.strip()


def _init_repo(path: Path, branch: str = "main") -> Path:
    path.mkdir(parents=True, exist_ok=True)
    _git(path, "init", "-b", branch)
    _git(path, "config", "user.email", "test@example.com")
    _git(path, "config", "user.name", "Test User")
    (path / "base.txt").write_text("base\n", encoding="utf-8")
    _git(path, "add", "base.txt")
    _git(path, "commit", "-m", "initial")
    return path


def _norm(path: Path) -> str:
    return os.path.normcase(os.path.normpath(str(path.resolve())))


@pytest.fixture(autouse=True)
def _isolate_git_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)


def test_detect_worktree_state_main_and_linked(tmp_path: Path) -> None:
    main_repo = _init_repo(tmp_path / "main")
    linked = tmp_path / "linked"
    _git(main_repo, "worktree", "add", str(linked), "-b", "feat/work")

    main_state = detect_worktree_state(main_repo)
    assert main_state.is_linked_worktree is False
    assert main_state.is_submodule is False
    assert main_state.branch == "main"
    assert main_state.dirty_count == 0
    assert _norm(main_state.main_root) == _norm(main_repo)
    assert _norm(main_state.git_dir) == _norm(main_state.git_common_dir)

    linked_state = detect_worktree_state(linked)
    assert linked_state.is_linked_worktree is True
    assert linked_state.is_submodule is False
    assert linked_state.branch == "feat/work"
    assert linked_state.dirty_count == 0
    assert _norm(linked_state.main_root) == _norm(main_repo)
    assert _norm(linked_state.git_dir) != _norm(linked_state.git_common_dir)


def test_detect_worktree_state_counts_rename_as_single_dirty_entry(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path / "repo")
    (repo / "keep.txt").write_text("keep\n", encoding="utf-8")
    _git(repo, "add", "keep.txt")
    _git(repo, "commit", "-m", "add keep")
    _git(repo, "mv", "keep.txt", "renamed.txt")

    state = detect_worktree_state(repo)
    assert state.dirty_count == 1


@pytest.mark.parametrize("branch", ["main", "master"])
def test_evaluate_worktree_guard_solo_vs_blocked_on_protected_branch(
    tmp_path: Path, branch: str
) -> None:
    repo = _init_repo(tmp_path / f"repo-{branch}", branch=branch)

    # Solo with 0, 1, or 2 dirty/untracked files passes.
    assert evaluate_worktree_guard(repo) == []
    (repo / "one.txt").write_text("1\n", encoding="utf-8")
    (repo / "two.txt").write_text("2\n", encoding="utf-8")
    assert evaluate_worktree_guard(repo, active_work_items=1) == []

    # Parallel mode and concurrent active work items block even with <= 2 dirty files.
    parallel_findings = evaluate_worktree_guard(repo, parallel=True)
    assert len(parallel_findings) == 1
    assert parallel_findings[0].rule == "worktree-main-blocked"
    assert "git worktree add" in (parallel_findings[0].fix or "")

    active_findings = evaluate_worktree_guard(repo, active_work_items=2)
    assert len(active_findings) == 1
    assert active_findings[0].rule == "worktree-main-blocked"

    # More than 2 dirty/untracked files blocks solo mode.
    (repo / "three.txt").write_text("3\n", encoding="utf-8")
    dirty_findings = evaluate_worktree_guard(repo)
    assert len(dirty_findings) == 1
    assert dirty_findings[0].rule == "worktree-main-blocked"

    # Linked worktree passes even when parallel=True and dirty > 2.
    linked = tmp_path / f"linked-{branch}"
    _git(repo, "worktree", "add", str(linked), "-b", f"feat/{branch}")
    for idx in range(3):
        (linked / f"f{idx}.txt").write_text(f"{idx}\n", encoding="utf-8")
    assert evaluate_worktree_guard(linked, parallel=True, active_work_items=3) == []

    # Feature branch in main worktree passes even when parallel=True and dirty > 2.
    _git(repo, "checkout", "-b", "feat/local")
    assert evaluate_worktree_guard(repo, parallel=True, active_work_items=3) == []


def test_evaluate_worktree_guard_submodule_parallel_protected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _init_repo(tmp_path / "sub")
    real_run_git = run_git

    def fake_run_git(
        repo_root: Path,
        args: Sequence[str],
        *,
        timeout: float = 10.0,
        preserve_newlines: bool = False,
    ) -> subprocess.CompletedProcess[str]:
        if list(args) == ["rev-parse", "--show-superproject-working-tree"]:
            return subprocess.CompletedProcess(
                args=["git", *args],
                returncode=0,
                stdout=f"{tmp_path / 'super'}\n",
                stderr="",
            )
        return real_run_git(
            repo_root,
            args,
            timeout=timeout,
            preserve_newlines=preserve_newlines,
        )

    monkeypatch.setattr("vibe.core.worktree.run_git", fake_run_git)

    # Non-parallel passes; parallel on main blocks with worktree-submodule-guard.
    assert evaluate_worktree_guard(repo, parallel=False) == []
    findings_main = evaluate_worktree_guard(repo, parallel=True)
    assert len(findings_main) == 1
    assert findings_main[0].rule == "worktree-submodule-guard"

    # Detached HEAD + parallel also triggers worktree-submodule-guard.
    _git(repo, "checkout", "--detach", "HEAD")
    findings_detached = evaluate_worktree_guard(repo, parallel=True)
    assert len(findings_detached) == 1
    assert findings_detached[0].rule == "worktree-submodule-guard"

    # Feature branch inside submodule passes even with parallel=True.
    _git(repo, "checkout", "-b", "feat/sub")
    assert evaluate_worktree_guard(repo, parallel=True) == []


@pytest.mark.parametrize(
    ("raw_path", "expected"),
    [
        (".claude/worktrees/task-a", True),
        ("C:\\Repo\\.CLAUDE\\Worktrees\\task-a", True),
        ("C:/Users/dev/.codex/worktrees/abc", True),
        ("C:\\Users\\DEV\\.CODEX\\WORKTREES\\abc", True),
        (Path("C:\\Users\\dev\\.gemini\\antigravity-cli\\worktrees\\run-1\\worker"), True),
        ("/home/dev/.GEMINI/Antigravity-CLI/Worktrees/run-1", True),
        ("C:\\repo\\.codex\\other\\..\\worktrees\\agent-1", True),
        ("C:\\repo\\.claude\\worktrees\\..\\..\\scratch", False),
        ("C:\\repo\\.claude\\other\\worktrees", False),
        ("C:\\repo\\my.codex\\worktrees\\x", False),
        ("C:\\repo\\linked-worktree", False),
    ],
)
def test_is_harness_owned_path(raw_path: Path | str, expected: bool) -> None:
    assert is_harness_owned_path(raw_path) is expected


def test_list_worktrees_and_cleanup_safety(tmp_path: Path) -> None:
    main_repo = _init_repo(tmp_path / "main")
    base_sha = _git(main_repo, "rev-parse", "HEAD")

    harness_wt = tmp_path / ".codex" / "worktrees" / "agent-1"
    wip_dirty_wt = tmp_path / "wip-dirty"
    wip_unmerged_wt = tmp_path / "wip-unmerged"
    scratch_wt = tmp_path / "scratch-merged"
    locked_wt = tmp_path / "scratch-locked"
    detached_wt = tmp_path / "scratch-detached"

    _git(main_repo, "worktree", "add", str(harness_wt), "-b", "agent/one", base_sha)
    _git(main_repo, "worktree", "add", str(wip_dirty_wt), "-b", "feat/dirty", base_sha)
    (wip_dirty_wt / "dirty.txt").write_text("wip\n", encoding="utf-8")

    _git(main_repo, "worktree", "add", str(wip_unmerged_wt), "-b", "feat/unmerged", base_sha)
    (wip_unmerged_wt / "new.txt").write_text("new\n", encoding="utf-8")
    _git(wip_unmerged_wt, "add", "new.txt")
    _git(wip_unmerged_wt, "commit", "-m", "unmerged commit")

    _git(main_repo, "worktree", "add", str(scratch_wt), "-b", "feat/merged", base_sha)
    _git(main_repo, "worktree", "add", str(locked_wt), "-b", "feat/locked", base_sha)
    _git(main_repo, "worktree", "lock", str(locked_wt))
    _git(main_repo, "worktree", "add", "--detach", str(detached_wt), base_sha)

    entries = list_worktrees(main_repo, base_ref="main")
    by_path = {_norm(entry.path): entry for entry in entries}

    assert by_path[_norm(main_repo)].kind == "main"
    assert by_path[_norm(harness_wt)].kind == "harness-owned"
    assert by_path[_norm(wip_dirty_wt)].kind == "wip"
    assert by_path[_norm(wip_dirty_wt)].is_dirty is True
    assert by_path[_norm(wip_unmerged_wt)].kind == "wip"
    assert by_path[_norm(wip_unmerged_wt)].is_merged is False
    assert by_path[_norm(scratch_wt)].kind == "scratch"
    assert by_path[_norm(scratch_wt)].is_merged is True
    assert by_path[_norm(locked_wt)].kind == "scratch"
    assert by_path[_norm(locked_wt)].is_locked is True
    assert by_path[_norm(detached_wt)].kind == "scratch"
    assert by_path[_norm(detached_wt)].branch is None

    # Detached worktree with unmerged commit stays wip (never scratch).
    detached_unmerged = tmp_path / "wip-detached-unmerged"
    _git(main_repo, "worktree", "add", "--detach", str(detached_unmerged), base_sha)
    (detached_unmerged / "orphan.txt").write_text("orphan\n", encoding="utf-8")
    _git(detached_unmerged, "add", "orphan.txt")
    _git(detached_unmerged, "commit", "-m", "detached unmerged")
    unmerged_entries = {_norm(e.path): e for e in list_worktrees(main_repo, base_ref="main")}
    assert unmerged_entries[_norm(detached_unmerged)].kind == "wip"
    assert unmerged_entries[_norm(detached_unmerged)].is_merged is False
    assert check_worktree_cleanup(main_repo, detached_unmerged, base_ref="main").safe is False

    # Refusals
    for blocked in (main_repo, harness_wt, wip_dirty_wt, wip_unmerged_wt, locked_wt):
        verdict = check_worktree_cleanup(main_repo, blocked, base_ref="main")
        assert verdict.safe is False
        assert verdict.commands == ()
        assert verdict.reason

    unknown = check_worktree_cleanup(main_repo, tmp_path / "does-not-exist", base_ref="main")
    assert unknown.safe is False
    assert unknown.commands == ()

    # Approved cleanup places cd <main_root> before git worktree remove -- <path>.
    approved = check_worktree_cleanup(main_repo, scratch_wt, base_ref="main")
    assert approved.safe is True
    assert len(approved.commands) == 2
    assert approved.commands[0].startswith("cd ")
    assert approved.commands[1].startswith("git worktree remove -- ")
    assert str(by_path[_norm(main_repo)].path) in approved.commands[0]
    assert str(by_path[_norm(scratch_wt)].path) in approved.commands[1]

    # Without base_ref, unknown merge state stays wip (never scratch).
    no_base_entries = {_norm(e.path): e for e in list_worktrees(main_repo)}
    assert no_base_entries[_norm(detached_wt)].kind == "wip"
    assert no_base_entries[_norm(detached_wt)].is_merged is None
    assert no_base_entries[_norm(scratch_wt)].kind == "wip"
    assert no_base_entries[_norm(scratch_wt)].is_merged is None


def test_build_review_package_valid_and_errors(tmp_path: Path) -> None:
    non_git = tmp_path / "not-a-repo"
    non_git.mkdir()
    with pytest.raises(GitError):
        detect_worktree_state(non_git)
    with pytest.raises(GitError):
        list_worktrees(non_git)
    with pytest.raises(GitError):
        check_worktree_cleanup(non_git, non_git)
    with pytest.raises(GitError):
        build_review_package(non_git, "HEAD")

    repo = _init_repo(tmp_path / "repo")
    base_sha = _git(repo, "rev-parse", "HEAD")

    (repo / "z_file.txt").write_text("z\n", encoding="utf-8")
    _git(repo, "add", "z_file.txt")
    _git(repo, "commit", "-m", "add z")

    (repo / "a_file.txt").write_text("a\n", encoding="utf-8")
    _git(repo, "add", "a_file.txt")
    _git(repo, "commit", "-m", "add a")
    head_sha = _git(repo, "rev-parse", "HEAD")

    pkg = build_review_package(repo, base_sha)
    assert pkg.base_ref == base_sha
    assert pkg.head_sha == head_sha
    assert pkg.commit_count == 2
    assert pkg.ahead == 2
    assert pkg.behind == 0
    assert pkg.changed_files == ("a_file.txt", "z_file.txt")
    assert "2 files changed" in pkg.diff_stat

    # Invalid and flag-injection refs fail closed with GitError.
    for bad_ref in ("", "   ", "-h", "--all", "nonexistent-ref"):
        with pytest.raises(GitError):
            build_review_package(repo, bad_ref)
        with pytest.raises(GitError):
            list_worktrees(repo, base_ref=bad_ref)

    # Non-ancestor base ref fails closed with GitError.
    _git(repo, "checkout", "-b", "other", base_sha)
    (repo / "other.txt").write_text("other\n", encoding="utf-8")
    _git(repo, "add", "other.txt")
    _git(repo, "commit", "-m", "other commit")
    other_sha = _git(repo, "rev-parse", "HEAD")
    _git(repo, "checkout", "main")

    with pytest.raises(GitError, match="not an ancestor"):
        build_review_package(repo, other_sha)
