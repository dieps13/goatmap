"""Git subprocess wrappers."""

import os
import subprocess
from collections.abc import Sequence
from pathlib import Path

from vibe.core.models import GitError


def run_git(
    repo_root: Path,
    args: Sequence[str],
    *,
    timeout: float = 10.0,
) -> subprocess.CompletedProcess[str]:
    """Run git without shell=True using UTF-8 output handling."""
    try:
        return subprocess.run(
            ["git", *args],
            cwd=repo_root,
            shell=False,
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


def commit_exists(repo_root: Path, commit_ref: str) -> bool:
    """Return True when commit_ref resolves to an existing git commit object."""
    cleaned = commit_ref.strip()
    if not cleaned or cleaned.startswith("-"):
        return False
    proc = run_git(repo_root, ["cat-file", "-e", f"{cleaned}^{{commit}}"])
    return proc.returncode == 0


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
