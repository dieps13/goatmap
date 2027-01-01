"""Unit tests for baa.core.fs safety, atomic write, encoding, and fence primitives."""

import errno
import hashlib
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import pytest

from baa.core import (
    SafetyError,
    atomic_create_new_text,
    atomic_write_text,
    elapsed_ms,
    ensure_within_root,
    read_text_and_sha256,
    read_text_utf8,
    refuse_reparse_chain,
    resolve_executable,
    update_fenced_block,
)


def test_atomic_write_and_read_utf8_roundtrip(tmp_path: Path) -> None:
    target = tmp_path / "nested" / "hello.txt"
    atomic_write_text(target, "line1\nline2 \u03b1 utf8\n", root=tmp_path)

    assert read_text_utf8(target, root=tmp_path) == "line1\nline2 \u03b1 utf8\n"
    assert list(target.parent.glob("*.camp")) == []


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
    assert list(tmp_path.glob("*.camp")) == []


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
    assert list(tmp_path.glob("*.camp")) == []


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
        base = real_lstat(path)
        if Path(path).name == "junction_dir":
            return SimpleNamespace(
                st_mode=base.st_mode,
                st_nlink=base.st_nlink,
                st_reparse_tag=0xA0000003,
            )
        return base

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
    assert created == "<!-- goat:start -->\nmanaged line\n<!-- goat:end -->\n"

    existing_no_fence = "# User Title\n\nCustom rule\n"
    appended = update_fenced_block(existing_no_fence, "managed line")
    assert appended == (
        "# User Title\n\nCustom rule\n\n"
        "<!-- goat:start -->\nmanaged line\n<!-- goat:end -->\n"
    )

    existing_with_fence = (
        "# Header\n<!-- goat:start -->\nold content\n<!-- goat:end -->\n# Footer\n"
    )
    replaced = update_fenced_block(existing_with_fence, "new content")
    assert replaced == (
        "# Header\n<!-- goat:start -->\nnew content\n<!-- goat:end -->\n# Footer\n"
    )

    broken_cases = [
        "<!-- goat:start -->\norphan start\n",
        "orphan end\n<!-- goat:end -->\n",
        "<!-- goat:end -->\nreversed\n<!-- goat:start -->\n",
        "<!-- goat:start -->\n<!-- goat:start -->\n<!-- goat:end -->\n",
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
    text_out, digest = read_text_and_sha256(env_file, root=tmp_path)
    assert text_out == "KEY=1\n"
    assert len(digest) == 64


def test_resolve_executable_prefers_active_env_and_ignores_cwd_decoy(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    resolved_self = resolve_executable(sys.executable)
    assert resolved_self is not None
    assert Path(resolved_self).resolve() == Path(sys.executable).resolve()

    env_bin = tmp_path / "env_bin"
    env_bin.mkdir()
    path_bin = tmp_path / "path_bin"
    path_bin.mkdir()
    cwd_dir = tmp_path / "cwd"
    cwd_dir.mkdir()
    ext = ".cmd" if os.name == "nt" else ""
    env_tool = env_bin / f"baatool{ext}"
    path_tool = path_bin / f"baatool{ext}"
    cwd_decoy = cwd_dir / f"baatool{ext}"
    for tool in (env_tool, path_tool, cwd_decoy):
        tool.write_text("echo ok\n", encoding="utf-8")
        if os.name != "nt":
            tool.chmod(0o755)

    monkeypatch.setattr(sys, "executable", str(env_bin / "python"))
    monkeypatch.setenv("PATH", str(path_bin))
    monkeypatch.chdir(cwd_dir)

    found = resolve_executable("baatool")
    assert found is not None
    assert Path(found).resolve() == env_tool.resolve()

    sub = tmp_path / "repo" / "scripts"
    sub.mkdir(parents=True)
    rel_tool = sub / f"check{ext}"
    rel_tool.write_text("echo ok\n", encoding="utf-8")
    if os.name != "nt":
        rel_tool.chmod(0o755)
    found_rel = resolve_executable(f"./scripts/check{ext}", cwd=tmp_path / "repo")
    assert found_rel is not None
    assert Path(found_rel).resolve() == rel_tool.resolve()

    assert resolve_executable("") is None
    assert resolve_executable("   ") is None
    assert resolve_executable("definitely_missing_goat_exe_xyz_999") is None


def test_resolve_executable_prefers_cwd_venv_skips_symlink_and_checks_scripts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ext = ".cmd" if os.name == "nt" else ""
    repo = tmp_path / "repo"
    venv_bin = repo / ".venv" / ("Scripts" if os.name == "nt" else "bin")
    venv_bin.mkdir(parents=True)
    venv_tool = venv_bin / f"projtool{ext}"
    venv_tool.write_text("echo venv\n", encoding="utf-8")
    if os.name != "nt":
        venv_tool.chmod(0o755)

    # Bare cwd decoy must still be ignored.
    decoy = repo / f"decoytool{ext}"
    decoy.write_text("echo decoy\n", encoding="utf-8")
    if os.name != "nt":
        decoy.chmod(0o755)

    global_py = tmp_path / "global_py"
    global_scripts = global_py / "Scripts"
    global_py.mkdir()
    global_scripts.mkdir()
    global_tool = global_py / f"projtool{ext}"
    global_tool.write_text("echo global\n", encoding="utf-8")
    if os.name != "nt":
        global_tool.chmod(0o755)
    scripts_tool = global_scripts / f"scriptonly{ext}"
    scripts_tool.write_text("echo scripts\n", encoding="utf-8")

    monkeypatch.setattr(sys, "executable", str(global_py / "python"))
    monkeypatch.setenv("PATH", "")

    found_venv = resolve_executable("projtool", cwd=repo)
    assert found_venv is not None
    assert Path(found_venv).resolve() == venv_tool.resolve()
    assert resolve_executable("decoytool", cwd=repo) is None

    if os.name == "nt":
        found_scripts = resolve_executable("scriptonly", cwd=repo)
        assert found_scripts is not None
        assert Path(found_scripts).resolve() == scripts_tool.resolve()

    # Symlinked cwd/.venv must be skipped safely without raising SafetyError.
    real_is_symlink = Path.is_symlink

    def fake_is_symlink(self: Path) -> bool:
        if self.name == ".venv":
            return True
        return real_is_symlink(self)

    monkeypatch.setattr(Path, "is_symlink", fake_is_symlink)
    fallback = resolve_executable("projtool", cwd=repo)
    assert fallback is not None
    assert Path(fallback).resolve() == global_tool.resolve()


def test_atomic_write_refuses_hardlinks(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target = tmp_path / "shared.txt"
    target.write_text("original", encoding="utf-8")
    resolved_target = target.resolve()
    real_lstat = os.lstat

    def fake_lstat(path: str | os.PathLike[str]) -> object:
        base = real_lstat(path)
        if Path(path) in (target, resolved_target):
            return SimpleNamespace(st_mode=base.st_mode, st_nlink=2, st_reparse_tag=0)
        return base

    monkeypatch.setattr(os, "lstat", fake_lstat)
    with pytest.raises(SafetyError, match="Hardlink refused"):
        atomic_write_text(target, "overwrite", root=tmp_path)


def test_read_and_sha256_refuse_hardlinks_when_requested(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target = tmp_path / "shared.txt"
    target.write_text("original", encoding="utf-8")
    resolved_target = target.resolve()
    real_lstat = os.lstat

    def fake_lstat(path: str | os.PathLike[str]) -> object:
        base = real_lstat(path)
        if Path(path) in (target, resolved_target):
            return SimpleNamespace(st_mode=base.st_mode, st_nlink=2, st_reparse_tag=0)
        return base

    monkeypatch.setattr(os, "lstat", fake_lstat)
    assert read_text_utf8(target, root=tmp_path) == "original"
    content, digest = read_text_and_sha256(target, root=tmp_path)
    assert content == "original"
    assert len(digest) == 64

    with pytest.raises(SafetyError, match="Hardlink refused"):
        read_text_utf8(target, root=tmp_path, refuse_hardlink=True)

    with pytest.raises(SafetyError, match="Hardlink refused"):
        read_text_and_sha256(target, root=tmp_path, refuse_hardlink=True)


def test_elapsed_ms_clamps_negative_deltas() -> None:
    assert elapsed_ms(time.perf_counter() + 10.0) == 0
    assert elapsed_ms(time.perf_counter() - 0.02) >= 0


@pytest.mark.parametrize(
    "bad_path",
    ["C:foo.txt", pytest.param("\\rooted.txt", marks=pytest.mark.skipif(
        os.name != "nt", reason="Windows rooted backslash path"
    ))],
)
def test_ensure_within_root_refuses_drive_relative_and_rooted_paths(
    tmp_path: Path,
    bad_path: str,
) -> None:
    with pytest.raises(SafetyError, match="Drive-relative or rooted path refused"):
        ensure_within_root(tmp_path, Path(bad_path))


def test_ensure_within_root_refuses_wsl_symlink_and_allows_cloud_placeholder(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    wsl_link = tmp_path / "wsl_link"
    wsl_link.mkdir()
    cloud_file = tmp_path / "cloud.txt"
    cloud_file.write_text("ok", encoding="utf-8")
    resolved_wsl = wsl_link.resolve()
    resolved_cloud = cloud_file.resolve()
    real_lstat = os.lstat

    def fake_lstat(path: str | os.PathLike[str]) -> object:
        base = real_lstat(path)
        p = Path(path)
        if p in (wsl_link, resolved_wsl):
            return SimpleNamespace(st_mode=base.st_mode, st_nlink=1, st_reparse_tag=0xA000001D)
        if p in (cloud_file, resolved_cloud):
            return SimpleNamespace(st_mode=base.st_mode, st_nlink=1, st_reparse_tag=0x9000001A)
        return base

    monkeypatch.setattr(os, "lstat", fake_lstat)
    with pytest.raises(SafetyError, match="Symlink or junction refused"):
        ensure_within_root(tmp_path, wsl_link)
    assert ensure_within_root(tmp_path, cloud_file) == resolved_cloud


def test_refuse_reparse_chain_stops_at_boundary_and_rejects_links(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    nested = tmp_path / "gitdir" / "info" / "exclude"
    nested.parent.mkdir(parents=True)
    nested.write_text("", encoding="utf-8")
    refuse_reparse_chain(nested, stop_at=tmp_path)

    real_is_symlink = Path.is_symlink

    def fake_is_symlink(self: Path) -> bool:
        if self.name == "info":
            return True
        return real_is_symlink(self)

    monkeypatch.setattr(Path, "is_symlink", fake_is_symlink)
    with pytest.raises(SafetyError, match="Symlink or junction refused"):
        refuse_reparse_chain(nested, stop_at=tmp_path)


def test_read_text_and_sha256_normalizes_eol_and_opt_out(tmp_path: Path) -> None:
    lf = tmp_path / "lf.md"
    crlf = tmp_path / "crlf.md"
    cr = tmp_path / "cr.md"
    bom_crlf = tmp_path / "bom_crlf.md"
    lf.write_bytes(b"line1\nline2\n")
    crlf.write_bytes(b"line1\r\nline2\r\n")
    cr.write_bytes(b"line1\rline2\r")
    bom_crlf.write_bytes(b"\xef\xbb\xbfline1\r\nline2\r\n")

    expected = hashlib.sha256(b"line1\nline2\n").hexdigest()
    for path in (lf, crlf, cr, bom_crlf):
        _text, digest = read_text_and_sha256(path, root=tmp_path, allow_bom=True)
        assert digest == expected

    _raw_text, raw_digest = read_text_and_sha256(
        crlf, root=tmp_path, allow_bom=True, normalize_eol=False
    )
    assert raw_digest == hashlib.sha256(b"line1\r\nline2\r\n").hexdigest()
    assert raw_digest != expected


def test_atomic_create_new_text_exclusive_safety_and_threads(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target = tmp_path / "runs" / "receipt.md"
    assert atomic_create_new_text(target, "first\r\n", root=tmp_path) is True
    assert atomic_create_new_text(target, "second\n", root=tmp_path) is False
    assert target.read_bytes() == b"first\n"

    with pytest.raises(SafetyError, match="escapes repository root"):
        atomic_create_new_text(tmp_path / ".." / "escape.md", "nope", root=tmp_path)

    real_is_symlink = Path.is_symlink

    def fake_is_symlink(self: Path) -> bool:
        if self.name == "sym_runs":
            return True
        return real_is_symlink(self)

    monkeypatch.setattr(Path, "is_symlink", fake_is_symlink)
    with pytest.raises(SafetyError, match="Symlink or junction refused"):
        atomic_create_new_text(tmp_path / "sym_runs" / "a.md", "nope", root=tmp_path)
    monkeypatch.undo()

    contested = tmp_path / "runs" / "race.md"

    def attempt(idx: int) -> bool:
        return atomic_create_new_text(contested, f"worker-{idx}\n", root=tmp_path)

    with ThreadPoolExecutor(max_workers=8) as pool:
        outcomes = list(pool.map(attempt, range(8)))
    assert outcomes.count(True) == 1
    assert outcomes.count(False) == 7
    assert contested.read_text(encoding="utf-8").startswith("worker-")


def test_resolve_executable_falls_back_to_linked_worktree_main_venv(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ext = ".cmd" if os.name == "nt" else ""
    main_repo = tmp_path / "main"
    venv_bin = main_repo / ".venv" / ("Scripts" if os.name == "nt" else "bin")
    venv_bin.mkdir(parents=True)
    main_tool = venv_bin / f"wttool{ext}"
    main_tool.write_text("echo main\n", encoding="utf-8")
    if os.name != "nt":
        main_tool.chmod(0o755)

    wt_gitdir = main_repo / ".git" / "worktrees" / "wt1"
    wt_gitdir.mkdir(parents=True)
    (wt_gitdir / "commondir").write_text("../..\n", encoding="utf-8")

    wt_root = tmp_path / "wt1"
    wt_root.mkdir()
    (wt_root / ".git").write_text(f"gitdir: {wt_gitdir}\n", encoding="utf-8")

    empty_bin = tmp_path / "empty_bin"
    empty_bin.mkdir()
    monkeypatch.setattr(sys, "executable", str(empty_bin / "python"))
    monkeypatch.setenv("PATH", "")

    found = resolve_executable("wttool", cwd=wt_root)
    assert found is not None
    assert Path(found).resolve() == main_tool.resolve()

    rel_tool = f".venv/{'Scripts' if os.name == 'nt' else 'bin'}/wttool{ext}"
    found_rel = resolve_executable(rel_tool, cwd=wt_root)
    assert found_rel is not None
    assert Path(found_rel).resolve() == main_tool.resolve()

    real_is_symlink = Path.is_symlink

    def fake_is_symlink(self: Path) -> bool:
        if self.name == ".venv" and self.parent.resolve() == main_repo.resolve():
            return True
        return real_is_symlink(self)

    monkeypatch.setattr(Path, "is_symlink", fake_is_symlink)
    assert resolve_executable("wttool", cwd=wt_root) is None
    assert resolve_executable(rel_tool, cwd=wt_root) is None
    escape_rel = f".venv/{'Scripts' if os.name == 'nt' else 'bin'}/../wttool{ext}"
    assert resolve_executable(escape_rel, cwd=wt_root) is None
