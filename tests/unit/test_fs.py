"""Unit tests for vibe.core.fs safety, atomic write, encoding, and fence primitives."""

import errno
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from vibe.core import (
    SafetyError,
    atomic_write_text,
    ensure_within_root,
    read_text_utf8,
    sha256_file,
    update_fenced_block,
)


def test_atomic_write_and_read_utf8_roundtrip(tmp_path: Path) -> None:
    target = tmp_path / "nested" / "hello.txt"
    atomic_write_text(target, "line1\nline2 \u03b1 utf8\n", root=tmp_path)

    assert read_text_utf8(target, root=tmp_path) == "line1\nline2 \u03b1 utf8\n"
    assert list(target.parent.glob("*.tmp")) == []


def test_atomic_write_retries_windows_eperm_and_succeeds(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target = tmp_path / "retry.txt"
    real_replace = os.replace
    attempts = 0

    def flaky_replace(src: str | os.PathLike[str], dst: str | os.PathLike[str]) -> None:
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            raise PermissionError(errno.EPERM, "Simulated Windows file lock")
        real_replace(src, dst)

    monkeypatch.setattr(os, "replace", flaky_replace)
    atomic_write_text(target, "recovered", root=tmp_path, max_retries=5, base_delay=0.0)

    assert attempts == 3
    assert target.read_text(encoding="utf-8") == "recovered"
    assert list(tmp_path.glob("*.tmp")) == []


def test_atomic_write_cleans_temp_on_retry_exhaustion(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target = tmp_path / "locked.txt"

    def always_locked(src: str | os.PathLike[str], dst: str | os.PathLike[str]) -> None:
        _ = (src, dst)
        raise PermissionError(errno.EPERM, "Always locked")

    monkeypatch.setattr(os, "replace", always_locked)

    with pytest.raises(SafetyError, match="Atomic write failed"):
        atomic_write_text(target, "never lands", root=tmp_path, max_retries=2, base_delay=0.0)

    assert not target.exists()
    assert list(tmp_path.glob("*.tmp")) == []


def test_ensure_within_root_rejects_lexical_traversal(tmp_path: Path) -> None:
    with pytest.raises(SafetyError, match="escapes repository root"):
        ensure_within_root(tmp_path, Path("../escape.txt"))

    with pytest.raises(SafetyError, match="escapes repository root"):
        ensure_within_root(tmp_path, tmp_path / "sub" / ".." / ".." / "escape.txt")


def test_ensure_within_root_refuses_symlinks_and_junctions(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real_is_symlink = Path.is_symlink

    def fake_is_symlink(self: Path) -> bool:
        if self.name == "evil_link":
            return True
        return real_is_symlink(self)

    monkeypatch.setattr(Path, "is_symlink", fake_is_symlink)
    with pytest.raises(SafetyError, match="Symlink or junction refused"):
        ensure_within_root(tmp_path, tmp_path / "evil_link" / "secret.txt")

    monkeypatch.undo()
    junction_dir = tmp_path / "junction_dir"
    junction_dir.mkdir()
    real_lstat = os.lstat

    def fake_lstat(path: str | os.PathLike[str]) -> object:
        if Path(path).name == "junction_dir":
            return SimpleNamespace(st_reparse_tag=0xA0000003)
        return real_lstat(path)

    monkeypatch.setattr(os, "lstat", fake_lstat)
    with pytest.raises(SafetyError, match="Symlink or junction refused"):
        ensure_within_root(tmp_path, Path("junction_dir/file.txt"))


def test_read_text_utf8_bom_and_utf16_rejection(tmp_path: Path) -> None:
    utf8_bom = tmp_path / "bom.txt"
    utf8_bom.write_bytes(b"\xef\xbb\xbfhello")
    assert read_text_utf8(utf8_bom, root=tmp_path, allow_bom=True) == "hello"

    utf16_le = tmp_path / "utf16le.txt"
    utf16_le.write_bytes(b"\xff\xfe" + "hello".encode("utf-16-le"))
    with pytest.raises(SafetyError, match="UTF-16 LE"):
        read_text_utf8(utf16_le, root=tmp_path, allow_bom=True)

    utf16_be = tmp_path / "utf16be.txt"
    utf16_be.write_bytes(b"\xfe\xff" + "hello".encode("utf-16-be"))
    with pytest.raises(SafetyError, match="UTF-16 BE"):
        read_text_utf8(utf16_be, root=tmp_path, allow_bom=True)

    invalid_utf8 = tmp_path / "bad.bin"
    invalid_utf8.write_bytes(b"\x80\xff")
    with pytest.raises(SafetyError, match="Invalid UTF-8"):
        read_text_utf8(invalid_utf8, root=tmp_path)


def test_update_fenced_block_preserves_user_edits_and_rejects_broken_markers() -> None:
    created = update_fenced_block(None, "managed line")
    assert created == "<!-- vibe:start -->\nmanaged line\n<!-- vibe:end -->\n"

    existing_no_fence = "# User Title\n\nCustom rule\n"
    appended = update_fenced_block(existing_no_fence, "managed line")
    assert appended == (
        "# User Title\n\nCustom rule\n\n<!-- vibe:start -->\nmanaged line\n<!-- vibe:end -->\n"
    )

    existing_with_fence = (
        "# Header\n<!-- vibe:start -->\nold content\n<!-- vibe:end -->\n# Footer\n"
    )
    replaced = update_fenced_block(existing_with_fence, "new content")
    assert replaced == "# Header\n<!-- vibe:start -->\nnew content\n<!-- vibe:end -->\n# Footer\n"

    broken_cases = [
        "<!-- vibe:start -->\norphan start\n",
        "orphan end\n<!-- vibe:end -->\n",
        "<!-- vibe:end -->\nreversed\n<!-- vibe:start -->\n",
        "<!-- vibe:start -->\n<!-- vibe:start -->\n<!-- vibe:end -->\n",
    ]
    for broken in broken_cases:
        with pytest.raises(SafetyError, match="fenced block"):
            update_fenced_block(broken, "body")


def test_bare_dotfile_handling(tmp_path: Path) -> None:
    env_file = Path(".env")
    assert env_file.suffix == ""

    atomic_write_text(env_file, "KEY=1\n", root=tmp_path)
    checked = ensure_within_root(tmp_path, env_file)
    assert checked == tmp_path.resolve() / ".env"
    assert read_text_utf8(env_file, root=tmp_path) == "KEY=1\n"
    assert len(sha256_file(env_file, root=tmp_path)) == 64
