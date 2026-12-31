"""Git subprocess wrappers."""

import os
import subprocess
from collections.abc import Sequence
from pathlib import Path, PurePosixPath

from baa.core.models import GitError


def run_git(
    repo_root: Path,
    args: Sequence[str],
    *,
    timeout: float = 10.0,
) -> subprocess.CompletedProcess[str]:
    """Run git without shell=True using UTF-8 output handling."""
    env = {
        **os.environ,
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_OPTIONAL_LOCKS": "0",
    }
    try:
        return subprocess.run(
            ["git", *args],
            cwd=repo_root,
            env=env,
            shell=False,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError as exc:
        raise GitError(
            "git executable not found on PATH.",
            fix="Install Git and ensure 'git' is available on PATH.",
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise GitError(
            f"git {' '.join(args)} timed out after {timeout}s.",
            fix="Verify repository health and retry.",
        ) from exc
    except OSError as exc:
        raise GitError(
            f"Failed to execute git in {repo_root}: {exc}",
            fix="Verify repository directory and git installation.",
        ) from exc


def resolve_git_path(repo_root: Path, rel_path: str) -> Path:
    """Resolve a git-managed path via `git rev-parse --git-path` (worktree-safe)."""
    is_drive_relative = (
        len(rel_path) >= 2 and rel_path[0].isalpha() and rel_path[1] == ":"
    )
    if (
        not rel_path
        or rel_path != rel_path.strip()
        or any(ord(ch) < 32 or ord(ch) == 127 for ch in rel_path)
        or rel_path.startswith("-")
        or "\\" in rel_path
        or bool(Path(rel_path).drive)
        or is_drive_relative
        or Path(rel_path).is_absolute()
        or PurePosixPath(rel_path).is_absolute()
        or ".." in PurePosixPath(rel_path).parts
    ):
        raise GitError(
            f"Invalid git path: '{rel_path}'.",
            fix="Pass a normalized POSIX relative git path without '..' or backslashes.",
        )
    proc = run_git(repo_root, ["rev-parse", "--git-path", rel_path])
    raw = proc.stdout.strip()
    if proc.returncode != 0 or not raw:
        detail = proc.stderr.strip() or f"exit code {proc.returncode}"
        raise GitError(
            f"Failed to resolve git path '{rel_path}': {detail}",
            fix="Ensure the target directory is inside a git repository and retry.",
        )
    raw_path = Path(raw)
    return raw_path if raw_path.is_absolute() else (repo_root / raw_path)


def is_git_repo(repo_root: Path) -> bool:
    """Return True when repo_root resides inside a git working tree."""
    proc = run_git(repo_root, ["rev-parse", "--is-inside-work-tree"])
    return proc.returncode == 0 and proc.stdout.strip().lower() == "true"


def get_hooks_path(repo_root: Path) -> str | None:
    """Read git config core.hooksPath; return None when unset."""
    proc = run_git(repo_root, ["config", "--get", "core.hooksPath"])
    if proc.returncode == 0:
        value = proc.stdout.strip()
        return value or None
    if proc.returncode == 1 and not proc.stderr.strip():
        return None
    detail = proc.stderr.strip() or f"exit code {proc.returncode}"
    raise GitError(
        f"Failed to read git core.hooksPath: {detail}",
        fix="Verify git configuration inside the repository.",
    )


def set_hooks_path(repo_root: Path, hooks_path: str) -> None:
    """Configure git core.hooksPath inside repo_root."""
    if not hooks_path.strip():
        raise GitError(
            "Hooks path must not be empty.",
            fix="Pass a valid hooks directory such as '.githooks'.",
        )
    proc = run_git(repo_root, ["config", "core.hooksPath", hooks_path])
    if proc.returncode != 0:
        detail = proc.stderr.strip() or f"exit code {proc.returncode}"
        raise GitError(
            f"Failed to set git core.hooksPath: {detail}",
            fix="Ensure the target directory is a git repository and retry.",
        )


def get_head_commit(repo_root: Path) -> str | None:
    """Return the full HEAD commit SHA, or None when HEAD is unborn."""
    if not is_git_repo(repo_root):
        raise GitError(
            "Target directory is not inside a git repository.",
            fix="Run inside a git repository or initialize with 'git init'.",
        )
    proc = run_git(repo_root, ["rev-parse", "--verify", "--quiet", "HEAD"])
    if proc.returncode != 0:
        return None
    sha = proc.stdout.strip()
    return sha or None


def commit_exists(repo_root: Path, commit_ref: str) -> bool:
    """Return True when commit_ref resolves to an existing git commit object."""
    cleaned = commit_ref.strip()
    if not cleaned or cleaned.startswith("-"):
        return False
    proc = run_git(repo_root, ["cat-file", "-e", f"{cleaned}^{{commit}}"])
    return proc.returncode == 0


def is_shallow_repo(repo_root: Path) -> bool:
    """Return True when the git repository is a shallow clone."""
    proc = run_git(repo_root, ["rev-parse", "--is-shallow-repository"])
    return proc.returncode == 0 and proc.stdout.strip().lower() == "true"


def commit_is_ancestor(repo_root: Path, commit_ref: str) -> bool:
    """Return True when commit_ref is reachable from HEAD."""
    cleaned = commit_ref.strip()
    if not cleaned or cleaned.startswith("-"):
        return False
    proc = run_git(repo_root, ["merge-base", "--is-ancestor", cleaned, "HEAD"])
    return proc.returncode == 0


def has_head_commit(repo_root: Path) -> bool:
    """Return True when the repository has at least one commit at HEAD."""
    if not is_git_repo(repo_root):
        raise GitError(
            "Target directory is not inside a git repository.",
            fix="Run inside a git repository or initialize with 'git init'.",
        )
    proc = run_git(repo_root, ["rev-parse", "--verify", "--quiet", "HEAD"])
    return proc.returncode == 0


def validate_git_ref(repo_root: Path, ref: str) -> None:
    """Verify ref resolves to an existing commit without allowing flag injection."""
    if not is_git_repo(repo_root):
        raise GitError(
            "Target directory is not inside a git repository.",
            fix="Run inside a git repository or initialize with 'git init'.",
        )
    cleaned = ref.strip()
    if not cleaned or cleaned.startswith("-"):
        raise GitError(
            f"Invalid git reference: '{ref}'.",
            fix="Pass a valid commit, branch, or tag ref.",
        )
    proc = run_git(repo_root, ["rev-parse", "--verify", "--quiet", f"{cleaned}^{{commit}}"])
    if proc.returncode != 0:
        raise GitError(
            f"Git reference not found: '{cleaned}'.",
            fix="Pass an existing commit, branch, or tag ref.",
        )


def list_repo_files(repo_root: Path) -> list[str]:
    """Return sorted tracked and non-ignored untracked POSIX paths that still exist."""
    proc = run_git(
        repo_root,
        ["ls-files", "-z", "--cached", "--others", "--exclude-standard"],
    )
    if proc.returncode != 0:
        detail = proc.stderr.strip() or f"exit code {proc.returncode}"
        raise GitError(
            f"Failed to list repository files: {detail}",
            fix="Ensure the target directory is a git repository and retry.",
        )

    seen: set[str] = set()
    for raw_entry in proc.stdout.split("\0"):
        if not raw_entry:
            continue
        rel = raw_entry.replace("\\", "/")
        if rel in seen:
            continue
        if os.path.lexists(repo_root / rel):
            seen.add(rel)
    return sorted(seen)


def is_path_tracked_clean(repo_root: Path, rel_path: str) -> bool:
    """Return True when rel_path is committed in HEAD and clean relative to HEAD."""
    norm = rel_path.replace("\\", "/").strip()
    if (
        not norm
        or norm.startswith("-")
        or any(ord(ch) < 32 or ord(ch) == 127 for ch in norm)
    ):
        return False
    if not has_head_commit(repo_root):
        return False
    committed = run_git(repo_root, ["cat-file", "-e", f"HEAD:{norm}"])
    if committed.returncode != 0:
        return False
    clean = run_git(repo_root, ["diff", "--quiet", "HEAD", "--", norm])
    return clean.returncode == 0


def list_worktrees(repo_root: Path) -> list[dict[str, object]]:
    """Return git worktrees with path, branch, short head, current, locked, and prunable flags."""
    if not is_git_repo(repo_root):
        return []
    if (repo_root / ".git").exists():
        current_raw = str(repo_root)
    else:
        top_proc = run_git(repo_root, ["rev-parse", "--show-toplevel"])
        current_raw = (
            top_proc.stdout.strip()
            if top_proc.returncode == 0 and top_proc.stdout.strip()
            else str(repo_root)
        )
    current_norm = os.path.normcase(Path(current_raw).resolve().as_posix())
    proc = run_git(repo_root, ["worktree", "list", "--porcelain"])
    if proc.returncode != 0:
        return []
    entries: list[dict[str, object]] = []
    current: dict[str, object] = {}

    def flush() -> None:
        if "path" in current:
            wt_path = str(current["path"])
            entries.append(
                {
                    "path": wt_path,
                    "branch": str(current.get("branch", "")),
                    "head": str(current.get("head", "")),
                    "current": os.path.normcase(wt_path) == current_norm,
                    "locked": bool(current.get("locked", False)),
                    "prunable": bool(current.get("prunable", False)),
                }
            )
        current.clear()

    for line in proc.stdout.splitlines():
        if not line.strip():
            flush()
            continue
        if line.startswith("worktree "):
            raw_path = line[len("worktree ") :].strip()
            if raw_path:
                current["path"] = Path(raw_path).resolve().as_posix()
        elif line.startswith("HEAD "):
            sha = line[len("HEAD ") :].strip()
            current["head"] = sha[:7]
        elif line.startswith("branch "):
            ref = line[len("branch ") :].strip()
            current["branch"] = ref.removeprefix("refs/heads/")
        elif line == "detached":
            current["branch"] = "(detached)"
        elif line == "bare":
            current["branch"] = "(bare)"
        elif line == "locked" or line.startswith("locked "):
            current["locked"] = True
        elif line == "prunable" or line.startswith("prunable "):
            current["prunable"] = True
    flush()
    return entries


def get_diff_name_status(
    repo_root: Path,
    base: str | None = None,
) -> list[tuple[str, str, str | None]]:
    """Return (status, path, old_path) tuples for git diff against merge-base, HEAD, or index."""
    if base is not None:
        validate_git_ref(repo_root, base)
        cleaned_base = base.strip()
        effective_base = cleaned_base
        if has_head_commit(repo_root):
            mb_proc = run_git(repo_root, ["merge-base", cleaned_base, "HEAD"])
            mb_sha = mb_proc.stdout.strip()
            if mb_proc.returncode == 0 and mb_sha:
                effective_base = mb_sha
        args = ["diff", "--name-status", "-z", effective_base, "--"]
    elif has_head_commit(repo_root):
        args = ["diff", "--name-status", "-z", "HEAD", "--"]
    else:
        args = ["diff", "--cached", "--name-status", "-z", "--"]

    proc = run_git(repo_root, args)
    if proc.returncode != 0:
        detail = proc.stderr.strip() or f"exit code {proc.returncode}"
        raise GitError(
            f"Failed to inspect git diff status: {detail}",
            fix="Verify repository health and retry.",
        )

    tokens = [tok for tok in proc.stdout.split("\0") if tok != ""]
    changes: list[tuple[str, str, str | None]] = []
    idx = 0
    while idx < len(tokens):
        raw_status = tokens[idx]
        idx += 1
        code = raw_status[0].upper()
        if code in {"R", "C"} and idx + 1 < len(tokens):
            old_path = tokens[idx].replace("\\", "/")
            new_path = tokens[idx + 1].replace("\\", "/")
            idx += 2
            changes.append((code, new_path, old_path))
        elif idx < len(tokens):
            path = tokens[idx].replace("\\", "/")
            idx += 1
            changes.append((code, path, None))
    return changes


def get_current_branch(repo_root: Path) -> str:
    """Return active branch name, short detached HEAD SHA, or '(unborn)'."""
    proc = run_git(repo_root, ["symbolic-ref", "--short", "-q", "HEAD"])
    if proc.returncode == 0:
        branch = proc.stdout.strip()
        if branch:
            return branch
    head = get_head_commit(repo_root)
    return head[:7] if head is not None else "(unborn)"


def get_dirty_count(repo_root: Path) -> int:
    """Return count of modified, staged, or untracked entries in git status."""
    proc = run_git(repo_root, ["status", "--porcelain=v1", "-z"])
    if proc.returncode != 0:
        detail = proc.stderr.strip() or f"exit code {proc.returncode}"
        raise GitError(
            f"Failed to inspect git status: {detail}",
            fix="Verify repository health and retry.",
        )
    tokens = [tok for tok in proc.stdout.split("\0") if tok]
    count = 0
    idx = 0
    while idx < len(tokens):
        entry = tokens[idx]
        idx += 1
        count += 1
        if len(entry) >= 2 and (entry[0] in {"R", "C"} or entry[1] in {"R", "C"}):
            idx += 1
    return count


def list_matching_tags(repo_root: Path, pattern: str) -> list[str]:
    """Return sorted git tag names matching pattern without allowing flag injection."""
    if (
        not pattern
        or pattern != pattern.strip()
        or pattern.startswith("-")
        or any(ord(ch) < 32 or ord(ch) == 127 for ch in pattern)
    ):
        raise GitError(
            f"Invalid git tag pattern: '{pattern}'.",
            fix="Pass a non-empty tag glob pattern without leading '-' or control characters.",
        )
    proc = run_git(repo_root, ["tag", "-l", "--", pattern])
    if proc.returncode != 0:
        detail = proc.stderr.strip() or f"exit code {proc.returncode}"
        raise GitError(
            f"Failed to list git tags matching '{pattern}': {detail}",
            fix="Verify repository health and retry.",
        )
    return sorted(line.strip() for line in proc.stdout.splitlines() if line.strip())


def get_recent_commits(repo_root: Path, *, limit: int = 3) -> list[str]:
    """Return up to limit recent one-line commits, or [] when HEAD is unborn."""
    if limit <= 0 or not has_head_commit(repo_root):
        return []
    proc = run_git(repo_root, ["log", "-n", str(limit), "--oneline"])
    if proc.returncode != 0:
        detail = proc.stderr.strip() or f"exit code {proc.returncode}"
        raise GitError(
            f"Failed to read recent commits: {detail}",
            fix="Verify repository health and retry.",
        )
    return [line.strip() for line in proc.stdout.splitlines() if line.strip()]
