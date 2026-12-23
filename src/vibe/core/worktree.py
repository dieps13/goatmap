"""Conditional worktree guard, porcelain classification, cleanup checks, and review packages."""

import os
import posixpath
import shlex
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from vibe.core.fs import ensure_within_root
from vibe.core.git_utils import is_git_repo, run_git, validate_git_ref
from vibe.core.models import Finding, GitError

WorktreeKind = Literal["main", "harness-owned", "wip", "scratch"]

_PROTECTED_BRANCHES = frozenset({"main", "master"})
_MAX_SOLO_DIRTY_FILES = 2
_MAX_SOLO_ACTIVE_WORK = 1
_HARNESS_WORKTREE_PREFIXES: tuple[tuple[str, ...], ...] = (
    (".claude", "worktrees"),
    (".codex", "worktrees"),
    (".gemini", "antigravity-cli", "worktrees"),
)
_HEX_DIGITS = frozenset("0123456789abcdefABCDEF")


@dataclass(frozen=True, slots=True)
class WorktreeState:
    """Resolved git worktree and branch state for a repository directory."""

    repo_root: Path
    git_dir: Path
    git_common_dir: Path
    main_root: Path
    is_linked_worktree: bool
    is_submodule: bool
    branch: str | None
    dirty_count: int


@dataclass(frozen=True, slots=True)
class WorktreeEntry:
    """Classified entry from git worktree list --porcelain."""

    path: Path
    head: str
    branch: str | None
    kind: WorktreeKind
    is_dirty: bool
    is_merged: bool | None
    is_locked: bool
    is_prunable: bool


@dataclass(frozen=True, slots=True)
class CleanupCheck:
    """Safety verdict and suggested command sequence for removing a worktree."""

    safe: bool
    reason: str
    commands: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ReviewPackage:
    """Deterministic BASE..HEAD review metadata without raw source echoes."""

    base_ref: str
    head_sha: str
    commit_count: int
    ahead: int
    behind: int
    changed_files: tuple[str, ...]
    diff_stat: str


@dataclass(frozen=True, slots=True)
class _RawWorktree:
    path: Path
    head: str
    branch: str | None
    is_bare: bool
    is_locked: bool
    is_prunable: bool


def _norm_path(path: Path | str) -> str:
    return os.path.normcase(os.path.normpath(os.path.abspath(str(path))))


def _require_git_repo(repo_root: Path) -> Path:
    safe_root = ensure_within_root(repo_root, repo_root)
    if not is_git_repo(safe_root):
        raise GitError(
            "Target directory is not inside a git repository.",
            fix="Run inside a git repository or initialize with 'git init'.",
        )
    return safe_root


def _parse_worktree_porcelain(output: str) -> list[_RawWorktree]:
    records: list[_RawWorktree] = []
    current_path: Path | None = None
    head = ""
    branch: str | None = None
    is_bare = False
    is_locked = False
    is_prunable = False

    def flush() -> None:
        nonlocal current_path, head, branch, is_bare, is_locked, is_prunable
        if current_path is not None:
            records.append(
                _RawWorktree(
                    path=current_path,
                    head=head,
                    branch=branch,
                    is_bare=is_bare,
                    is_locked=is_locked,
                    is_prunable=is_prunable,
                )
            )
        current_path = None
        head = ""
        branch = None
        is_bare = False
        is_locked = False
        is_prunable = False

    for line in output.splitlines():
        if not line:
            flush()
        elif line.startswith("worktree "):
            flush()
            current_path = Path(line.removeprefix("worktree "))
        elif line.startswith("HEAD "):
            head = line.removeprefix("HEAD ").strip()
        elif line.startswith("branch "):
            raw_ref = line.removeprefix("branch ").strip()
            branch = raw_ref.removeprefix("refs/heads/") if raw_ref else None
        elif line == "detached":
            branch = None
        elif line == "bare":
            is_bare = True
        elif line == "locked" or line.startswith("locked "):
            is_locked = True
        elif line == "prunable" or line.startswith("prunable "):
            is_prunable = True

    flush()
    return records


def _list_worktree_records(safe_root: Path) -> list[_RawWorktree]:
    proc = run_git(safe_root, ["worktree", "list", "--porcelain"])
    if proc.returncode != 0:
        detail = proc.stderr.strip() or f"exit code {proc.returncode}"
        raise GitError(
            f"Failed to list git worktrees: {detail}",
            fix="Ensure the target directory is a valid git repository and retry.",
        )
    return _parse_worktree_porcelain(proc.stdout)


def _count_porcelain_dirty(worktree_root: Path) -> int:
    proc = run_git(worktree_root, ["status", "--porcelain", "-z"])
    if proc.returncode != 0:
        detail = proc.stderr.strip() or f"exit code {proc.returncode}"
        raise GitError(
            f"Failed to inspect git status: {detail}",
            fix="Ensure the target directory is a valid git repository and retry.",
        )
    tokens = proc.stdout.split("\0")
    count = 0
    idx = 0
    while idx < len(tokens):
        entry = tokens[idx]
        idx += 1
        if not entry:
            continue
        count += 1
        # Rename and copy entries emit an extra NUL-terminated source path token.
        if len(entry) >= 2 and (entry[0] in {"R", "C"} or entry[1] in {"R", "C"}):
            idx += 1
    return count


def _detect_state_and_records(repo_root: Path) -> tuple[WorktreeState, list[_RawWorktree]]:
    safe_root = _require_git_repo(repo_root)

    rev_proc = run_git(
        safe_root,
        [
            "rev-parse",
            "--path-format=absolute",
            "--git-dir",
            "--git-common-dir",
            "--show-toplevel",
        ],
    )
    rev_lines = [line.strip() for line in rev_proc.stdout.splitlines() if line.strip()]
    if rev_proc.returncode != 0 or len(rev_lines) < 3:
        detail = rev_proc.stderr.strip() or f"exit code {rev_proc.returncode}"
        raise GitError(
            f"Failed to resolve git worktree paths: {detail}",
            fix="Ensure the target directory is inside a healthy git repository.",
        )

    git_dir = Path(rev_lines[0])
    git_common_dir = Path(rev_lines[1])
    top_level = Path(rev_lines[2])

    sub_proc = run_git(safe_root, ["rev-parse", "--show-superproject-working-tree"])
    if sub_proc.returncode != 0:
        detail = sub_proc.stderr.strip() or f"exit code {sub_proc.returncode}"
        raise GitError(
            f"Failed to check submodule status: {detail}",
            fix="Ensure the target directory is inside a healthy git repository.",
        )
    is_submodule = bool(sub_proc.stdout.strip())

    sym_proc = run_git(safe_root, ["symbolic-ref", "--quiet", "--short", "HEAD"])
    if sym_proc.returncode == 0:
        branch: str | None = sym_proc.stdout.strip() or None
    elif sym_proc.returncode == 1 and not sym_proc.stderr.strip():
        branch = None
    else:
        detail = sym_proc.stderr.strip() or f"exit code {sym_proc.returncode}"
        raise GitError(
            f"Failed to determine current git branch: {detail}",
            fix="Verify repository HEAD state and retry.",
        )

    dirty_count = _count_porcelain_dirty(safe_root)
    records = _list_worktree_records(safe_root)
    main_root = records[0].path if records else git_common_dir.parent
    is_linked = _norm_path(git_dir) != _norm_path(git_common_dir)

    state = WorktreeState(
        repo_root=top_level,
        git_dir=git_dir,
        git_common_dir=git_common_dir,
        main_root=main_root,
        is_linked_worktree=is_linked,
        is_submodule=is_submodule,
        branch=branch,
        dirty_count=dirty_count,
    )
    return state, records


def detect_worktree_state(repo_root: Path) -> WorktreeState:
    """Detect linked-worktree, submodule, branch, and dirty-file state."""
    state, _records = _detect_state_and_records(repo_root)
    return state


def is_harness_owned_path(path: Path | str) -> bool:
    """Return True when path lies under a harness-owned worktrees directory."""
    normalized = posixpath.normpath(str(path).replace("\\", "/").lower())
    segments = tuple(seg for seg in normalized.split("/") if seg and seg != ".")
    for prefix in _HARNESS_WORKTREE_PREFIXES:
        span = len(prefix)
        for idx in range(len(segments) - span + 1):
            if segments[idx : idx + span] == prefix:
                return True
    return False


def evaluate_worktree_guard(
    repo_root: Path,
    *,
    parallel: bool = False,
    active_work_items: int = 0,
) -> list[Finding]:
    """Evaluate conditional worktree and protected-branch guard rules."""
    state = detect_worktree_state(repo_root)
    if state.is_submodule and parallel and (
        state.branch is None or state.branch in _PROTECTED_BRANCHES
    ):
        return [
            Finding(
                path=None,
                line=None,
                rule="worktree-submodule-guard",
                message=(
                    "Parallel work on a detached or protected submodule branch is blocked."
                ),
                fix=(
                    "Checkout a dedicated feature branch or linked worktree "
                    "inside the submodule before parallel edits."
                ),
            )
        ]

    if state.is_linked_worktree or state.branch not in _PROTECTED_BRANCHES:
        return []

    if (
        not parallel
        and state.dirty_count <= _MAX_SOLO_DIRTY_FILES
        and active_work_items <= _MAX_SOLO_ACTIVE_WORK
    ):
        return []

    reasons: list[str] = []
    if parallel:
        reasons.append("parallel mode active")
    if state.dirty_count > _MAX_SOLO_DIRTY_FILES:
        reasons.append(f"{state.dirty_count} dirty/untracked files (> {_MAX_SOLO_DIRTY_FILES})")
    if active_work_items > _MAX_SOLO_ACTIVE_WORK:
        reasons.append(
            f"{active_work_items} active work items (>= {_MAX_SOLO_ACTIVE_WORK + 1})"
        )
    detail = ", ".join(reasons)
    return [
        Finding(
            path=None,
            line=None,
            rule="worktree-main-blocked",
            message=f"Direct edits on '{state.branch}' in main worktree blocked ({detail}).",
            fix="Create an isolated linked worktree with 'git worktree add <dir> -b <branch>'",
        )
    ]


def _check_is_merged(safe_root: Path, head_sha: str, base_ref: str) -> bool | None:
    if not head_sha or not head_sha.strip("0"):
        return None
    if any(ch not in _HEX_DIGITS for ch in head_sha):
        raise GitError(
            f"Invalid worktree HEAD commit SHA: '{head_sha}'.",
            fix="Verify repository integrity with 'git worktree list --porcelain'.",
        )
    proc = run_git(safe_root, ["merge-base", "--is-ancestor", head_sha, base_ref])
    if proc.returncode == 0:
        return True
    if proc.returncode == 1:
        return False
    detail = proc.stderr.strip() or f"exit code {proc.returncode}"
    raise GitError(
        f"Failed to check merge status against '{base_ref}': {detail}",
        fix="Verify the base reference exists and retry.",
    )


def list_worktrees(repo_root: Path, *, base_ref: str | None = None) -> list[WorktreeEntry]:
    """List and classify all registered worktrees from git worktree list --porcelain."""
    state, records = _detect_state_and_records(repo_root)
    cleaned_base: str | None = None
    if base_ref is not None:
        validate_git_ref(state.repo_root, base_ref)
        cleaned_base = base_ref.strip()

    norm_main_root = _norm_path(state.main_root)
    entries: list[WorktreeEntry] = []
    for idx, rec in enumerate(records):
        is_dirty = False
        if not rec.is_bare and not rec.is_prunable and rec.path.is_dir():
            safe_entry = ensure_within_root(rec.path, rec.path)
            is_dirty = _count_porcelain_dirty(safe_entry) > 0

        is_merged = (
            _check_is_merged(state.repo_root, rec.head, cleaned_base)
            if cleaned_base is not None
            else None
        )

        if idx == 0 or _norm_path(rec.path) == norm_main_root:
            kind: WorktreeKind = "main"
        elif is_harness_owned_path(rec.path):
            kind = "harness-owned"
        elif not is_dirty and is_merged is True:
            kind = "scratch"
        else:
            kind = "wip"

        entries.append(
            WorktreeEntry(
                path=rec.path,
                head=rec.head,
                branch=rec.branch,
                kind=kind,
                is_dirty=is_dirty,
                is_merged=is_merged,
                is_locked=rec.is_locked,
                is_prunable=rec.is_prunable,
            )
        )
    return entries


def check_worktree_cleanup(
    repo_root: Path,
    target_path: Path,
    *,
    base_ref: str | None = None,
) -> CleanupCheck:
    """Check whether removing target_path is safe without mutating git state."""
    state = detect_worktree_state(repo_root)
    entries = list_worktrees(repo_root, base_ref=base_ref)
    target_norm = _norm_path(target_path)

    entry = next((item for item in entries if _norm_path(item.path) == target_norm), None)
    if entry is None:
        return CleanupCheck(
            safe=False,
            reason="Worktree path not registered.",
            commands=(),
        )
    if entry.kind == "main":
        return CleanupCheck(
            safe=False,
            reason="Refusing to remove the main worktree.",
            commands=(),
        )
    if entry.kind == "harness-owned":
        return CleanupCheck(
            safe=False,
            reason="Refusing to remove a harness-owned worktree.",
            commands=(),
        )
    if entry.is_locked:
        return CleanupCheck(
            safe=False,
            reason="Refusing to remove a locked worktree.",
            commands=(),
        )
    if entry.is_prunable:
        return CleanupCheck(
            safe=False,
            reason="Worktree is prunable/missing; run 'git worktree prune' instead.",
            commands=(),
        )
    if not entry.path.is_dir():
        return CleanupCheck(
            safe=False,
            reason="Worktree path is missing or not a directory.",
            commands=(),
        )
    if entry.is_dirty:
        return CleanupCheck(
            safe=False,
            reason="Refusing to remove a dirty worktree with uncommitted changes.",
            commands=(),
        )
    if entry.kind == "wip":
        return CleanupCheck(
            safe=False,
            reason="Refusing to remove an unmerged WIP worktree.",
            commands=(),
        )
    quoted_main = shlex.quote(str(state.main_root))
    quoted_target = shlex.quote(str(entry.path))
    return CleanupCheck(
        safe=True,
        reason="Clean scratch worktree is safe to remove.",
        commands=(
            f"cd {quoted_main}",
            f"git worktree remove -- {quoted_target}",
        ),
    )


def build_review_package(repo_root: Path, base_ref: str) -> ReviewPackage:
    """Build deterministic BASE..HEAD review metadata after verifying ancestry."""
    safe_root = _require_git_repo(repo_root)
    validate_git_ref(safe_root, base_ref)
    cleaned_base = base_ref.strip()

    base_proc = run_git(safe_root, ["rev-parse", "--verify", f"{cleaned_base}^{{commit}}"])
    base_sha = base_proc.stdout.strip()
    if base_proc.returncode != 0 or not base_sha:
        detail = base_proc.stderr.strip() or f"exit code {base_proc.returncode}"
        raise GitError(
            f"Failed to resolve base commit '{cleaned_base}': {detail}",
            fix="Pass an existing commit, branch, or tag ref as base_ref.",
        )

    head_proc = run_git(safe_root, ["rev-parse", "HEAD"])
    head_sha = head_proc.stdout.strip()
    if head_proc.returncode != 0 or not head_sha:
        detail = head_proc.stderr.strip() or f"exit code {head_proc.returncode}"
        raise GitError(
            f"Failed to resolve HEAD commit: {detail}",
            fix="Ensure the repository has a valid HEAD commit and retry.",
        )

    anc_proc = run_git(safe_root, ["merge-base", "--is-ancestor", base_sha, head_sha])
    if anc_proc.returncode != 0:
        raise GitError(
            f"Base reference '{cleaned_base}' is not an ancestor of HEAD.",
            fix="Pass an ancestor commit, branch, or tag ref as base_ref.",
        )

    lr_proc = run_git(
        safe_root,
        ["rev-list", "--left-right", "--count", f"{base_sha}...{head_sha}"],
    )
    if lr_proc.returncode != 0:
        detail = lr_proc.stderr.strip() or f"exit code {lr_proc.returncode}"
        raise GitError(
            f"Failed to compute ahead/behind counts: {detail}",
            fix="Verify repository history and base_ref, then retry.",
        )
    lr_parts = lr_proc.stdout.strip().split()
    if len(lr_parts) != 2 or not all(part.isdigit() for part in lr_parts):
        raise GitError(
            "Malformed git rev-list ahead/behind output.",
            fix="Verify repository integrity and retry.",
        )
    behind = int(lr_parts[0])
    ahead = int(lr_parts[1])

    files_proc = run_git(
        safe_root,
        ["diff", "--name-only", "--no-renames", "-z", f"{base_sha}..{head_sha}", "--"],
    )
    if files_proc.returncode != 0:
        detail = files_proc.stderr.strip() or f"exit code {files_proc.returncode}"
        raise GitError(
            f"Failed to list changed files: {detail}",
            fix="Verify base_ref and repository health, then retry.",
        )
    changed_files = tuple(
        sorted(
            {
                entry.replace("\\", "/")
                for entry in files_proc.stdout.split("\0")
                if entry
            }
        )
    )

    stat_proc = run_git(
        safe_root,
        ["diff", "--stat", "--no-color", "--no-ext-diff", f"{cleaned_base}..HEAD", "--"],
    )
    if stat_proc.returncode != 0:
        detail = stat_proc.stderr.strip() or f"exit code {stat_proc.returncode}"
        raise GitError(
            f"Failed to compute diff stat: {detail}",
            fix="Verify base_ref and repository health, then retry.",
        )

    return ReviewPackage(
        base_ref=cleaned_base,
        head_sha=head_sha,
        commit_count=ahead,
        ahead=ahead,
        behind=behind,
        changed_files=changed_files,
        diff_stat=stat_proc.stdout.strip(),
    )
