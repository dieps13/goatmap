"""Git subprocess wrappers."""

import hashlib
import os
import subprocess
from collections.abc import Sequence
from pathlib import Path, PurePosixPath

from vibe.core.models import STATE_DIR, GitError, SafetyError


def run_git(
    repo_root: Path,
    args: Sequence[str],
    *,
    timeout: float = 10.0,
    preserve_newlines: bool = False,
) -> subprocess.CompletedProcess[str]:
    """Run git without shell=True using UTF-8 output handling."""
    try:
        if preserve_newlines:
            raw_proc = subprocess.run(
                ["git", *args],
                cwd=repo_root,
                shell=False,
                capture_output=True,
                timeout=timeout,
                check=False,
            )
            return subprocess.CompletedProcess(
                args=raw_proc.args,
                returncode=raw_proc.returncode,
                stdout=raw_proc.stdout.decode("utf-8", errors="replace"),
                stderr=raw_proc.stderr.decode("utf-8", errors="replace"),
            )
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


def _run_git_bytes(
    repo_root: Path,
    args: Sequence[str],
    *,
    input_bytes: bytes | None = None,
    timeout: float = 30.0,
) -> subprocess.CompletedProcess[bytes]:
    """Run git without shell=True and return raw stdout/stderr bytes."""
    try:
        if input_bytes is None:
            return subprocess.run(
                ["git", *args],
                cwd=repo_root,
                shell=False,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=timeout,
                check=False,
            )
        return subprocess.run(
            ["git", *args],
            cwd=repo_root,
            shell=False,
            input=input_bytes,
            capture_output=True,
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


def compute_commit_content_sha256(repo_root: Path, commit_ref: str) -> str:
    """Hash sorted (path, git_blob_oid) pairs for commit_ref (excluding .vibe/work/)."""
    cleaned = commit_ref.strip()
    if not cleaned or cleaned.startswith("-"):
        raise GitError(
            f"Invalid git reference: '{commit_ref}'.",
            fix="Pass a valid git commit SHA or ref.",
        )

    ls_proc = _run_git_bytes(repo_root, ["ls-tree", "-r", "-z", cleaned])
    if ls_proc.returncode != 0:
        detail = ls_proc.stderr.decode("utf-8", errors="replace").strip() or (
            f"exit code {ls_proc.returncode}"
        )
        raise GitError(
            f"Failed to inspect git tree for '{cleaned}': {detail}",
            fix="Verify the commit exists in this repository.",
        )

    work_prefix = f"{STATE_DIR}/work"
    items: list[tuple[str, str]] = []
    for entry in ls_proc.stdout.split(b"\x00"):
        if not entry:
            continue
        meta_raw, sep, path_raw = entry.partition(b"\t")
        if not sep:
            raise GitError(
                f"Malformed git ls-tree output for '{cleaned}'.",
                fix="Verify repository integrity with 'git fsck'.",
            )
        meta_parts = meta_raw.decode("ascii", errors="replace").split()
        if len(meta_parts) != 3:
            raise GitError(
                f"Malformed git ls-tree metadata for '{cleaned}'.",
                fix="Verify repository integrity with 'git fsck'.",
            )
        mode, obj_type, oid = meta_parts
        rel = path_raw.decode("utf-8", errors="replace").replace("\\", "/")
        if rel == work_prefix or rel.startswith(f"{work_prefix}/"):
            continue
        if mode == "120000":
            raise SafetyError(
                f"Symlink in git tree refused: {rel}",
                fix="Replace symlinks in git history/tree with regular files.",
            )
        if obj_type != "blob":
            continue
        items.append((rel, oid.lower()))

    items.sort(key=lambda pair: pair[0])
    hasher = hashlib.sha256()
    for rel, oid in items:
        hasher.update(f"{rel}\0{oid}\n".encode())
    return hasher.hexdigest()


def _format_git_stdin_path(path: str) -> str:
    """C-quote paths that git hash-object --stdin-paths would otherwise misparse."""
    if path.startswith('"') or any(ch in path for ch in ("\\", "\n", "\r")):
        escaped = (
            path.replace("\\", "\\\\")
            .replace('"', '\\"')
            .replace("\n", "\\n")
            .replace("\r", "\\r")
        )
        return f'"{escaped}"'
    return path


def _get_git_prefix(repo_root: Path) -> str:
    """Return the POSIX subdirectory prefix from git toplevel to repo_root."""
    proc = run_git(repo_root, ["rev-parse", "--show-prefix"])
    if proc.returncode != 0:
        detail = proc.stderr.strip() or f"exit code {proc.returncode}"
        raise GitError(
            f"Failed to determine git working tree prefix: {detail}",
            fix="Ensure the target directory is inside a git repository and retry.",
        )
    prefix = proc.stdout.strip().replace("\\", "/").lstrip("/")
    if prefix and not prefix.endswith("/"):
        prefix += "/"
    return prefix


def hash_workspace_blobs(repo_root: Path, rel_paths: Sequence[str]) -> list[str]:
    """Compute read-only git blob OIDs for rel_paths matching git commit filters."""
    if not rel_paths:
        return []
    prefix = _get_git_prefix(repo_root)
    stdin_lines = [_format_git_stdin_path(f"{prefix}{rel}") for rel in rel_paths]
    payload = ("\n".join(stdin_lines) + "\n").encode("utf-8")
    proc = _run_git_bytes(
        repo_root,
        ["hash-object", "--stdin-paths"],
        input_bytes=payload,
    )
    if proc.returncode != 0:
        detail = proc.stderr.decode("utf-8", errors="replace").strip() or (
            f"exit code {proc.returncode}"
        )
        raise GitError(
            f"Failed to hash workspace files with git: {detail}",
            fix="Verify repository files are readable and retry.",
        )
    oids = [
        line.strip().lower()
        for line in proc.stdout.decode("ascii", errors="replace").splitlines()
        if line.strip()
    ]
    if len(oids) != len(rel_paths):
        raise GitError(
            "Unexpected git hash-object output count.",
            fix="Verify repository file paths contain no malformed characters.",
        )
    return oids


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
            fix="Pass a valid commit, branch, or tag ref with --base <ref>.",
        )
    proc = run_git(repo_root, ["rev-parse", "--verify", "--quiet", f"{cleaned}^{{commit}}"])
    if proc.returncode != 0:
        raise GitError(
            f"Git reference not found: '{cleaned}'.",
            fix="Pass an existing commit, branch, or tag ref with --base <ref>.",
        )


def list_untracked_files(repo_root: Path) -> list[str]:
    """Return sorted non-ignored untracked POSIX paths that still exist."""
    proc = run_git(repo_root, ["ls-files", "-z", "--others", "--exclude-standard"])
    if proc.returncode != 0:
        detail = proc.stderr.strip() or f"exit code {proc.returncode}"
        raise GitError(
            f"Failed to list untracked files: {detail}",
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


def get_diff_name_status(
    repo_root: Path,
    base: str | None = None,
) -> list[tuple[str, str, str | None]]:
    """Return (status, path, old_path) tuples for git diff against base, HEAD, or index."""
    if base is not None:
        validate_git_ref(repo_root, base)
        args = ["diff", "--name-status", "-z", base.strip(), "--"]
    elif has_head_commit(repo_root):
        args = ["diff", "--name-status", "-z", "HEAD", "--"]
    else:
        args = ["diff", "--cached", "--name-status", "-z", "--"]

    proc = run_git(repo_root, args)
    if proc.returncode != 0:
        detail = proc.stderr.strip() or f"exit code {proc.returncode}"
        raise GitError(
            f"Failed to inspect git diff status: {detail}",
            fix="Verify repository health and --base reference, then retry.",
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


def get_unified_diff(repo_root: Path, base: str | None = None) -> str:
    """Return zero-context unified git diff against base, HEAD, or unborn index/worktree."""
    diff_flags = [
        "diff",
        "--unified=0",
        "--no-color",
        "--no-ext-diff",
        "--src-prefix=a/",
        "--dst-prefix=b/",
    ]
    if base is not None:
        validate_git_ref(repo_root, base)
        proc = run_git(repo_root, [*diff_flags, base.strip(), "--"], preserve_newlines=True)
        if proc.returncode != 0:
            detail = proc.stderr.strip() or f"exit code {proc.returncode}"
            raise GitError(
                f"Failed to compute git diff: {detail}",
                fix="Verify repository health and --base reference, then retry.",
            )
        return proc.stdout

    if has_head_commit(repo_root):
        proc = run_git(repo_root, [*diff_flags, "HEAD", "--"], preserve_newlines=True)
        if proc.returncode != 0:
            detail = proc.stderr.strip() or f"exit code {proc.returncode}"
            raise GitError(
                f"Failed to compute git diff: {detail}",
                fix="Verify repository health and retry.",
            )
        return proc.stdout

    staged = run_git(repo_root, [*diff_flags, "--cached", "--"], preserve_newlines=True)
    if staged.returncode != 0:
        detail = staged.stderr.strip() or f"exit code {staged.returncode}"
        raise GitError(
            f"Failed to compute staged git diff: {detail}",
            fix="Verify repository health and retry.",
        )
    unstaged = run_git(repo_root, [*diff_flags, "--"], preserve_newlines=True)
    if unstaged.returncode != 0:
        detail = unstaged.stderr.strip() or f"exit code {unstaged.returncode}"
        raise GitError(
            f"Failed to compute working tree git diff: {detail}",
            fix="Verify repository health and retry.",
        )
    return staged.stdout + unstaged.stdout
