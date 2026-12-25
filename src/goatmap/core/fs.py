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

from goatmap.core.models import FENCE_END, FENCE_START, SafetyError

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
) -> tuple[str, str]:
    """Read UTF-8 text and compute lowercase SHA-256 from the exact same bytes."""
    safe_path, raw = _read_checked_bytes(path, root=root, refuse_hardlink=refuse_hardlink)
    text = _decode_checked_bytes(raw, safe_path, allow_bom=allow_bom)
    return text, hashlib.sha256(raw).hexdigest()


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


def sha256_file(path: Path, *, root: Path | None = None, refuse_hardlink: bool = False) -> str:
    """Compute lowercase SHA-256 hex digest after containment and symlink validation."""
    safe_path = _resolve_checked_path(path, root)
    if refuse_hardlink:
        _refuse_hardlink(safe_path)
    try:
        data = safe_path.read_bytes()
    except OSError as exc:
        raise SafetyError(
            f"Cannot hash file {safe_path}: {exc}",
            fix="Verify the file exists and is readable.",
        ) from exc
    return hashlib.sha256(data).hexdigest()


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


def resolve_executable(executable: str, *, cwd: Path | None = None) -> str | None:
    """Resolve an executable preferring the active Python environment before PATH."""
    cleaned = executable.strip()
    if not cleaned:
        return None
    exe_path = Path(cleaned)
    if exe_path.is_absolute() or exe_path.parent != Path("."):
        base = exe_path if exe_path.is_absolute() or cwd is None else cwd / exe_path
        found = _find_in_dir(base.parent, base.name)
        if found is not None:
            return found
        return shutil.which(str(base)) if exe_path.is_absolute() else None

    env_bin = Path(sys.executable).parent
    found = _find_in_dir(env_bin, cleaned)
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
