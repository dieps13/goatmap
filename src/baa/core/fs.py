"""Safe filesystem, UTF-8 decoding, atomic write, and fenced-block primitives."""

import codecs
import errno
import hashlib
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

from baa.core.models import FENCE_END, FENCE_START, SafetyError

_DISALLOWED_REPARSE_TAGS = frozenset({
    0xA0000003,  # IO_REPARSE_TAG_MOUNT_POINT (junction)
    0xA000000C,  # IO_REPARSE_TAG_SYMLINK
    0xA000001D,  # IO_REPARSE_TAG_LX_SYMLINK (WSL symlink)
})
_DISALLOWED_BOMS: tuple[tuple[bytes, str], ...] = (
    (codecs.BOM_UTF32_LE, "UTF-32 LE"),
    (codecs.BOM_UTF32_BE, "UTF-32 BE"),
    (codecs.BOM_UTF16_LE, "UTF-16 LE"),
    (codecs.BOM_UTF16_BE, "UTF-16 BE"),
)
_RETRYABLE_ERRNOS = frozenset({errno.EPERM, errno.EACCES, errno.EBUSY})


def _is_disallowed_reparse_point(path: Path) -> bool:
    """Return True if path is a Windows junction, NT symlink, or WSL symlink reparse point."""
    try:
        stat_result = os.lstat(path)
    except FileNotFoundError:
        return False
    except OSError as exc:
        raise SafetyError(
            f"Cannot inspect path metadata for {path}: {exc}",
            fix="Check directory permissions and remove inaccessible links.",
        ) from exc
    reparse_tag: object = getattr(stat_result, "st_reparse_tag", 0)
    return isinstance(reparse_tag, int) and reparse_tag in _DISALLOWED_REPARSE_TAGS


def _refuse_link(path: Path) -> None:
    if path.is_symlink() or _is_disallowed_reparse_point(path):
        raise SafetyError(
            f"Symlink or junction refused: {path}",
            fix="Replace symlinks or directory junctions with regular files or directories.",
        )


def refuse_reparse_chain(path: Path, stop_at: Path | None = None) -> None:
    """Refuse symlinks and Windows reparse points on path and its parent chain."""
    stop_norm = (
        os.path.normcase(os.path.normpath(str(stop_at))) if stop_at is not None else None
    )
    current = path
    while True:
        _refuse_link(current)
        if stop_norm is not None:
            cur_norm = os.path.normcase(os.path.normpath(str(current)))
            if cur_norm == stop_norm:
                break
        if current == current.parent:
            break
        current = current.parent


def _refuse_hardlink(path: Path) -> None:
    try:
        stat_result = os.lstat(path)
    except FileNotFoundError:
        return
    except OSError as exc:
        raise SafetyError(
            f"Cannot inspect path metadata for {path}: {exc}",
            fix="Check directory permissions and retry.",
        ) from exc
    if stat_result.st_nlink > 1:
        raise SafetyError(
            f"Hardlink refused: {path}",
            fix="Replace hardlinked files with independent regular files.",
        )


def _is_contained(candidate_norm: str, base_norm: str) -> bool:
    try:
        common = os.path.commonpath([os.path.normcase(base_norm), os.path.normcase(candidate_norm)])
    except ValueError:
        return False
    return common == os.path.normcase(base_norm)


def ensure_within_root(root: Path, target: Path) -> Path:
    """Enforce lexical path containment under root and refuse symlinks on every segment."""
    _refuse_link(root)
    resolved_root = root.resolve()
    resolved_root_norm = os.path.normpath(str(resolved_root))

    if target.is_absolute():
        candidate_norm = os.path.normpath(str(target))
        raw_root_norm = os.path.normpath(os.path.abspath(str(root)))
        if _is_contained(candidate_norm, resolved_root_norm):
            rel_str = os.path.relpath(candidate_norm, resolved_root_norm)
        elif _is_contained(candidate_norm, raw_root_norm):
            rel_str = os.path.relpath(candidate_norm, raw_root_norm)
        else:
            raise SafetyError(
                f"Path escapes repository root: {target}",
                fix="Use a path inside the repository root.",
            )
    else:
        raw_target = str(target)
        is_win_drive_relative = (
            len(raw_target) >= 2 and raw_target[0].isalpha() and raw_target[1] == ":"
        )
        if target.drive or target.root or is_win_drive_relative:
            raise SafetyError(
                f"Drive-relative or rooted path refused: {target}",
                fix="Use a clean relative path inside the repository root.",
            )
        candidate_norm = os.path.normpath(str(resolved_root / target))
        if not _is_contained(candidate_norm, resolved_root_norm):
            raise SafetyError(
                f"Path escapes repository root: {target}",
                fix="Use a path inside the repository root.",
            )
        rel_str = os.path.relpath(candidate_norm, resolved_root_norm)

    rel_parts: tuple[str, ...] = () if rel_str == "." else Path(rel_str).parts
    current = resolved_root
    _refuse_link(current)
    for part in rel_parts:
        current = current / part
        _refuse_link(current)
    return current


def _resolve_checked_path(path: Path, root: Path | None) -> Path:
    if root is not None:
        return ensure_within_root(root, path)
    _refuse_link(path)
    return path


def _decode_checked_bytes(raw: bytes, safe_path: Path, *, allow_bom: bool) -> str:
    for bom, label in _DISALLOWED_BOMS:
        if raw.startswith(bom):
            raise SafetyError(
                f"Unsupported {label} encoding in {safe_path}",
                fix="Re-save the file as UTF-8 without UTF-16/UTF-32 BOM.",
            )

    encoding = "utf-8-sig" if allow_bom else "utf-8"
    try:
        return raw.decode(encoding)
    except UnicodeError as exc:
        raise SafetyError(
            f"Invalid UTF-8 content in {safe_path}: {exc}",
            fix="Re-save the file using valid UTF-8 encoding.",
        ) from exc


def _read_checked_bytes(
    path: Path,
    *,
    root: Path | None = None,
    refuse_hardlink: bool = False,
) -> tuple[Path, bytes]:
    safe_path = _resolve_checked_path(path, root)
    if refuse_hardlink:
        _refuse_hardlink(safe_path)
    try:
        return safe_path, safe_path.read_bytes()
    except OSError as exc:
        raise SafetyError(
            f"Cannot read file {safe_path}: {exc}",
            fix="Verify the file exists and is readable.",
        ) from exc


def read_text_utf8(
    path: Path,
    *,
    root: Path | None = None,
    allow_bom: bool = False,
    refuse_hardlink: bool = False,
) -> str:
    """Read UTF-8 text while refusing symlinks and UTF-16/UTF-32 BOM encodings."""
    safe_path, raw = _read_checked_bytes(path, root=root, refuse_hardlink=refuse_hardlink)
    return _decode_checked_bytes(raw, safe_path, allow_bom=allow_bom)


def read_text_and_sha256(
    path: Path,
    *,
    root: Path | None = None,
    allow_bom: bool = False,
    refuse_hardlink: bool = False,
    normalize_eol: bool = True,
) -> tuple[str, str]:
    """Read UTF-8 text and compute lowercase SHA-256 (LF-normalized by default)."""
    safe_path, raw = _read_checked_bytes(path, root=root, refuse_hardlink=refuse_hardlink)
    text = _decode_checked_bytes(raw, safe_path, allow_bom=allow_bom)
    digest_bytes = (
        text.replace("\r\n", "\n").replace("\r", "\n").encode("utf-8")
        if normalize_eol
        else raw
    )
    return text, hashlib.sha256(digest_bytes).hexdigest()


def atomic_create_new_text(
    path: Path,
    content: str,
    *,
    root: Path | None = None,
) -> bool:
    """Exclusively create a UTF-8 LF file with O_CREAT | O_EXCL; return False if it exists."""
    safe_path = _resolve_checked_path(path, root)
    try:
        safe_path.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise SafetyError(
            f"Cannot create parent directory for {safe_path}: {exc}",
            fix="Verify directory permissions and path validity.",
        ) from exc

    data = content.replace("\r\n", "\n").encode("utf-8")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    flags |= int(getattr(os, "O_BINARY", 0))
    flags |= int(getattr(os, "O_NOFOLLOW", 0))
    try:
        fd = os.open(safe_path, flags, 0o666)
    except FileExistsError:
        return False
    except OSError as exc:
        raise SafetyError(
            f"Cannot exclusively create file {safe_path}: {exc}",
            fix="Verify directory permissions and path validity.",
        ) from exc

    wrote_ok = False
    try:
        view = memoryview(data)
        written = 0
        while written < len(data):
            count = os.write(fd, view[written:])
            if count <= 0:
                raise OSError("Short write while creating file")
            written += count
        wrote_ok = True
    except OSError as exc:
        raise SafetyError(
            f"Failed to write file {safe_path}: {exc}",
            fix="Verify disk space and permissions, then retry.",
        ) from exc
    finally:
        with _suppress_close_oserror():
            os.close(fd)
        if not wrote_ok:
            safe_path.unlink(missing_ok=True)
    return True


def _suppress_close_oserror() -> "_SuppressCloseOSError":
    return _SuppressCloseOSError()


class _SuppressCloseOSError:
    def __enter__(self) -> None:
        return None

    def __exit__(self, exc_type: object, exc: object, tb: object) -> bool:
        del exc, tb
        return isinstance(exc_type, type) and issubclass(exc_type, OSError)


def atomic_write_text(
    path: Path,
    content: str,
    *,
    root: Path | None = None,
    max_retries: int = 5,
    base_delay: float = 0.02,
) -> None:
    """Atomically write UTF-8 text in target directory with Windows EPERM/EBUSY retry."""
    safe_path = _resolve_checked_path(path, root)
    _refuse_hardlink(safe_path)
    try:
        safe_path.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise SafetyError(
            f"Cannot create parent directory for {safe_path}: {exc}",
            fix="Verify directory permissions and path validity.",
        ) from exc

    tmp_path: Path | None = None
    replaced = False
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            dir=safe_path.parent,
            prefix=f".{safe_path.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            tmp_path = Path(handle.name)
            handle.write(content)
            handle.flush()

        attempts = max(1, max_retries)
        for attempt in range(attempts):
            try:
                os.replace(tmp_path, safe_path)
                replaced = True
                return
            except OSError as exc:
                retryable = isinstance(exc, PermissionError) or exc.errno in _RETRYABLE_ERRNOS
                if not retryable or attempt == attempts - 1:
                    raise SafetyError(
                        f"Atomic write failed for {safe_path}: {exc}",
                        fix="Close processes locking the file and retry.",
                    ) from exc
                if base_delay > 0:
                    time.sleep(base_delay * (2**attempt))
    except SafetyError:
        raise
    except (OSError, UnicodeError) as exc:
        raise SafetyError(
            f"Failed to write temporary file for {safe_path}: {exc}",
            fix="Verify disk space, permissions, and UTF-8 content.",
        ) from exc
    finally:
        if not replaced and tmp_path is not None:
            tmp_path.unlink(missing_ok=True)


def update_fenced_block(
    existing: str | None,
    body: str,
    *,
    start_marker: str = FENCE_START,
    end_marker: str = FENCE_END,
) -> str:
    """Insert or replace content inside managed fence markers without touching outside text."""
    body_clean = body.strip("\r\n")
    block_lines = (
        [start_marker, body_clean, end_marker]
        if body_clean
        else [start_marker, end_marker]
    )

    if existing is None or existing == "":
        return "\n".join(block_lines) + "\n"

    lines = existing.splitlines()
    start_idxs = [idx for idx, line in enumerate(lines) if line.strip() == start_marker]
    end_idxs = [idx for idx, line in enumerate(lines) if line.strip() == end_marker]

    if not start_idxs and not end_idxs:
        new_lines = list(lines)
        if new_lines and new_lines[-1].strip() != "":
            new_lines.append("")
        new_lines.extend(block_lines)
        return "\n".join(new_lines) + "\n"

    if len(start_idxs) == 1 and len(end_idxs) == 1 and start_idxs[0] < end_idxs[0]:
        s_idx = start_idxs[0]
        e_idx = end_idxs[0]
        new_lines = [*lines[:s_idx], *block_lines, *lines[e_idx + 1 :]]
        return "\n".join(new_lines) + "\n"

    raise SafetyError(
        "Damaged, reversed, or duplicate fenced block markers detected.",
        fix=f"Ensure a single '{start_marker}' ... '{end_marker}' pair exists.",
    )


def _find_in_dir(directory: Path, name: str) -> str | None:
    if not directory.is_dir():
        return None
    if os.name == "nt":
        pathext_raw = os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD")
        exts = [ext for ext in pathext_raw.split(";") if ext]
        if Path(name).suffix:
            candidates = [directory / name]
        else:
            candidates = [directory / f"{name}{ext}" for ext in exts]
            candidates.append(directory / name)
        for candidate in candidates:
            if candidate.is_file():
                return str(candidate.resolve())
        return None
    candidate = directory / name
    if candidate.is_file() and os.access(candidate, os.X_OK):
        return str(candidate.resolve())
    return None


def _linked_worktree_main_root(cwd: Path) -> Path | None:
    """Resolve the main repository root when cwd is a linked git worktree."""
    try:
        dot_git = cwd / ".git"
        _refuse_link(dot_git)
        if not dot_git.is_file():
            return None
        with dot_git.open("rb") as handle:
            raw = handle.read(4096)
        text = raw.decode("utf-8-sig")
        gitdir_value = ""
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("gitdir:"):
                gitdir_value = stripped.split(":", 1)[1].strip()
                break
        if not gitdir_value:
            return None
        gitdir_path = Path(gitdir_value)
        gitdir = gitdir_path if gitdir_path.is_absolute() else (cwd / gitdir_path)
        _refuse_link(gitdir)
        gitdir = gitdir.resolve()
        commondir_file = gitdir / "commondir"
        _refuse_link(commondir_file)
        if commondir_file.is_file():
            common_raw = commondir_file.read_text(encoding="utf-8-sig").strip()
            if common_raw:
                common_path = Path(common_raw)
                common_git = (
                    common_path if common_path.is_absolute() else (gitdir / common_path)
                )
                _refuse_link(common_git)
                common_git = common_git.resolve()
                if common_git.name == ".git" and common_git.is_dir():
                    return common_git.parent
        if gitdir.parent.name == "worktrees" and gitdir.parent.parent.name == ".git":
            return gitdir.parent.parent.parent
    except (OSError, UnicodeError, SafetyError):
        return None
    return None


def resolve_executable(executable: str, *, cwd: Path | None = None) -> str | None:
    """Resolve an executable preferring cwd/.venv, main worktree .venv, active env, then PATH."""
    cleaned = executable.strip()
    if not cleaned:
        return None
    exe_path = Path(cleaned)
    if exe_path.is_absolute() or exe_path.parent != Path("."):
        base = exe_path if exe_path.is_absolute() or cwd is None else cwd / exe_path
        found = _find_in_dir(base.parent, base.name)
        if found is not None:
            return found
        if not exe_path.is_absolute() and cwd is not None:
            rel_parts = tuple(part for part in exe_path.parts if part != ".")
            if (
                len(rel_parts) >= 3
                and rel_parts[:2] in {(".venv", "Scripts"), (".venv", "bin")}
                and ".." not in rel_parts
            ):
                main_root = _linked_worktree_main_root(cwd)
                if main_root is not None and main_root != cwd.resolve():
                    try:
                        main_venv_dir = ensure_within_root(main_root, exe_path.parent)
                    except SafetyError:
                        main_venv_dir = None
                    if main_venv_dir is not None:
                        found = _find_in_dir(main_venv_dir, exe_path.name)
                        if found is not None:
                            return found
        return shutil.which(str(base)) if exe_path.is_absolute() else None

    if cwd is not None:
        venv_rel = Path(".venv/Scripts") if os.name == "nt" else Path(".venv/bin")
        try:
            venv_bin = ensure_within_root(cwd, venv_rel)
        except SafetyError:
            venv_bin = None
        if venv_bin is not None:
            found = _find_in_dir(venv_bin, cleaned)
            if found is not None:
                return found
        main_root = _linked_worktree_main_root(cwd)
        if main_root is not None and main_root != cwd.resolve():
            try:
                main_venv_bin = ensure_within_root(main_root, venv_rel)
            except SafetyError:
                main_venv_bin = None
            if main_venv_bin is not None:
                found = _find_in_dir(main_venv_bin, cleaned)
                if found is not None:
                    return found

    env_bin = Path(sys.executable).parent
    found = _find_in_dir(env_bin, cleaned)
    if found is not None:
        return found
    if os.name == "nt":
        found = _find_in_dir(env_bin / "Scripts", cleaned)
        if found is not None:
            return found

    path_env = os.environ.get("PATH", "")
    for raw_entry in path_env.split(os.pathsep):
        entry = raw_entry.strip().strip('"')
        if not entry or (os.name == "nt" and entry == "."):
            continue
        found = _find_in_dir(Path(entry), cleaned)
        if found is not None:
            return found
    return None
