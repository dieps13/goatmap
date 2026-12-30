"""Unit tests for baa.gates.safety_scan."""

import json
import subprocess
from pathlib import Path
from typing import Any, BinaryIO, cast

import pytest

from baa.core import (
    BaaConfig,
    BudgetsConfig,
    CampConfig,
    CommandsConfig,
    DagConfig,
    ProtectedConfig,
)
from baa.gates.safety_scan import run_safety_scan


def _default_config() -> BaaConfig:
    return BaaConfig(
        version=2,
        budgets=BudgetsConfig(),
        dag=DagConfig(),
        protected=ProtectedConfig(),
        camp=CampConfig(),
        commands=CommandsConfig(),
    )


def _init_git_repo(repo_root: Path) -> None:
    subprocess.run(
        ["git", "init"],
        cwd=repo_root,
        shell=False,
        check=True,
        capture_output=True,
    )


def test_safety_scan_passes_clean_files_example_ignored_binary_and_bom(
    tmp_path: Path,
) -> None:
    _init_git_repo(tmp_path)
    (tmp_path / ".gitignore").write_text(".env\ngoat/camp/\n", encoding="utf-8")
    (tmp_path / ".env").write_text("SECRET_TOKEN=ignored-value\n", encoding="utf-8")
    (tmp_path / ".env.example").write_text("API_KEY=replace-me\n", encoding="utf-8")
    (tmp_path / "app.py").write_text("def add(a: int, b: int) -> int:\n    return a + b\n", "utf-8")
    (tmp_path / "bom.txt").write_bytes(b"\xef\xbb\xbfhello\n")
    fake_aws = "AKIA" + "0123456789ABCDEF"
    (tmp_path / "data.bin").write_bytes(b"hdr\x00" + fake_aws.encode("ascii"))
    tmp_logs = tmp_path / "goat" / "camp" / "logs"
    tmp_logs.mkdir(parents=True)
    (tmp_logs / "run.log").write_text(fake_aws + "\n", encoding="utf-8")

    result = run_safety_scan(tmp_path, _default_config())
    assert result.id == "safety"
    assert result.status == "pass"
    assert result.findings == ()


def test_safety_scan_scans_local_excluded_goat_files(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    exclude = tmp_path / ".git" / "info" / "exclude"
    exclude.write_text("goat/\n", encoding="utf-8")
    note = tmp_path / "goat" / "tracks" / "build" / "2026-12-24-demo" / "plan.md"
    note.parent.mkdir(parents=True)
    secret = "AKIA" + "0123456789ABCDEF"
    note.write_text(f"# Plan\ntoken = '{secret}'\n", encoding="utf-8")

    result = run_safety_scan(tmp_path, _default_config())
    assert result.status == "fail"
    assert result.findings[0].path == "goat/tracks/build/2026-12-24-demo/plan.md"
    assert result.findings[0].rule == "secret-aws-key"
    assert secret not in json.dumps(result.to_dict())


@pytest.mark.parametrize("filename", [".env", ".env.local", "server.key", "cert.pem"])
def test_safety_scan_flags_sensitive_files_without_reading_body(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, filename: str
) -> None:
    _init_git_repo(tmp_path)
    target = tmp_path / filename
    sentinel = "SUPER_SECRET_BODY_987654"
    target.write_text(f"TOKEN={sentinel}\n", encoding="utf-8")

    original_read_bytes = Path.read_bytes

    def guarded_read_bytes(self: Path) -> bytes:
        if self.name == filename:
            raise AssertionError(f"Sensitive file {self} must not be read")
        return original_read_bytes(self)

    monkeypatch.setattr(Path, "read_bytes", guarded_read_bytes)

    result = run_safety_scan(tmp_path, _default_config())
    assert result.status == "fail"
    assert result.findings[0].path == filename
    assert result.findings[0].rule == "sensitive-file"
    assert sentinel not in json.dumps(result.to_dict())


@pytest.mark.parametrize(
    ("rule_id", "secret", "markers"),
    [
        ("secret-aws-key", "AKIA" + "0123456789ABCDEF", ("AKIA", "012345", "ABCDEF")),
        ("secret-github-token", "ghp_" + "a" * 36, ("ghp_", "a" * 12)),
        (
            "secret-private-key",
            "-----BEGIN RSA " + "PRIVATE KEY-----",
            ("BEGIN RSA", "PRIVATE KEY", "-----"),
        ),
        (
            "secret-jwt",
            "eyJhbGciOiJIUzI1NiJ9" + "." + "eyJzdWIiOiIxMjM0NTY3ODkwIn0" + "." + "abc1234567890",
            ("eyJ", "JhbGci", "zdWIi", "abc123"),
        ),
        ("secret-api-token", "sk-live-" + "x" * 24, ("sk-live-", "x" * 12)),
    ],
)
def test_safety_scan_detects_secrets_and_redacts_output(
    tmp_path: Path, rule_id: str, secret: str, markers: tuple[str, ...]
) -> None:
    _init_git_repo(tmp_path)
    (tmp_path / "config.py").write_text(f"ok = 1\ntoken = '{secret}'\n", encoding="utf-8")

    result = run_safety_scan(tmp_path, _default_config())
    assert result.status == "fail"
    finding = result.findings[0]
    assert finding.path == "config.py"
    assert finding.line == 2
    assert finding.rule == rule_id
    serialized = json.dumps(result.to_dict())
    for marker in markers:
        assert marker not in serialized


@pytest.mark.parametrize("char", ["\u200b", "\u202e", "\u2066", "\ufeff", "\U000e0041"])
def test_safety_scan_detects_hidden_unicode_without_echoing(tmp_path: Path, char: str) -> None:
    _init_git_repo(tmp_path)
    (tmp_path / "note.txt").write_text(f"clean line\nprefix{char}suffix\n", encoding="utf-8")

    result = run_safety_scan(tmp_path, _default_config())
    assert result.status == "fail"
    finding = result.findings[0]
    assert finding.rule == "hidden-unicode"
    serialized = json.dumps(result.to_dict(), ensure_ascii=False)
    assert char not in serialized
    assert "prefix" not in serialized


def test_safety_scan_errors_for_non_git_and_symlink(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    non_git = run_safety_scan(tmp_path, _default_config())
    assert non_git.status == "error"
    assert non_git.findings[0].rule == "safety-error"

    _init_git_repo(tmp_path)
    (tmp_path / "linked.txt").write_text("hello\n", encoding="utf-8")
    original_is_symlink = Path.is_symlink

    def fake_is_symlink(self: Path) -> bool:
        if self.name == "linked.txt":
            return True
        return original_is_symlink(self)

    monkeypatch.setattr(Path, "is_symlink", fake_is_symlink)
    linked = run_safety_scan(tmp_path, _default_config())
    assert linked.status == "error"
    assert linked.findings[0].rule == "safety-error"


def test_safety_scan_skips_refs_pdfs_and_pdf_header_without_full_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _init_git_repo(tmp_path)
    fake_aws = "AKIA" + "0123456789ABCDEF"

    # literature/archive/ is skipped even if excluded or containing sensitive names/secrets.
    refs_dir = tmp_path / "literature" / "archive"
    refs_dir.mkdir(parents=True)
    (refs_dir / "paper.txt").write_text(fake_aws + "\n", encoding="utf-8")
    (refs_dir / ".env").write_text("SECRET=1\n", encoding="utf-8")
    subprocess.run(
        ["git", "add", "literature/archive/paper.txt"],
        cwd=tmp_path,
        shell=False,
        check=True,
        capture_output=True,
    )

    # %PDF- file outside literature/archive/ stops reading after the 8192-byte probe.
    pdf_path = tmp_path / "report.pdf"
    pdf_path.write_bytes(b"%PDF-1.7\n" + (b"A" * 16_384) + fake_aws.encode("ascii"))

    original_open = Path.open
    read_sizes: list[int] = []

    class _CountingReader:
        def __init__(self, inner: BinaryIO) -> None:
            self._inner = inner

        def __enter__(self) -> "_CountingReader":
            return self

        def __exit__(self, *args: object) -> None:
            self._inner.close()

        def read(self, size: int = -1) -> bytes:
            read_sizes.append(size)
            if size < 0:
                raise AssertionError("PDF file must not be read in full")
            return self._inner.read(size)

    def tracking_open(self: Path, mode: str = "r", *args: Any, **kwargs: Any) -> Any:
        handle: Any = original_open(self, mode, *args, **kwargs)
        if self.name == "report.pdf" and "b" in mode:
            return _CountingReader(cast(BinaryIO, handle))
        return handle

    monkeypatch.setattr(Path, "open", tracking_open)

    result = run_safety_scan(tmp_path, _default_config())
    assert result.status == "pass"
    assert result.findings == ()
    assert read_sizes == [8192]


def test_safety_scan_streams_large_text_file_across_chunks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _init_git_repo(tmp_path)
    fake_aws = "AKIA" + "0123456789ABCDEF"
    filler_lines = [("safe line " + ("x" * 90) + "\r\n") for _ in range(1100)]
    payload = "".join(filler_lines) + f"token = '{fake_aws}'\r\n" + "tail\r\n"
    target = tmp_path / "large.txt"
    target.write_bytes(payload.encode("utf-8"))
    assert target.stat().st_size > 100_000

    original_open = Path.open
    read_sizes: list[int] = []

    class _ChunkSpy:
        def __init__(self, inner: BinaryIO) -> None:
            self._inner = inner

        def __enter__(self) -> "_ChunkSpy":
            return self

        def __exit__(self, *args: object) -> None:
            self._inner.close()

        def read(self, size: int = -1) -> bytes:
            read_sizes.append(size)
            if size < 0:
                raise AssertionError("Text file must be streamed, not read unbounded")
            return self._inner.read(size)

    def tracking_open(self: Path, mode: str = "r", *args: Any, **kwargs: Any) -> Any:
        handle: Any = original_open(self, mode, *args, **kwargs)
        if self.name == "large.txt" and "b" in mode:
            return _ChunkSpy(cast(BinaryIO, handle))
        return handle

    monkeypatch.setattr(Path, "open", tracking_open)

    result = run_safety_scan(tmp_path, _default_config())
    assert result.status == "fail"
    assert len(result.findings) == 1
    finding = result.findings[0]
    assert finding.path == "large.txt"
    assert finding.line == 1101
    assert finding.rule == "secret-aws-key"
    assert fake_aws not in json.dumps(result.to_dict())
    assert all(size > 0 for size in read_sizes)
    assert len(read_sizes) >= 3


def test_safety_scan_skips_atomic_tmp_and_vanished_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _init_git_repo(tmp_path)
    goat_dir = tmp_path / "goat"
    goat_dir.mkdir()
    fake_aws = "AKIA" + "0123456789ABCDEF"
    (goat_dir / ".plan.md.abc123.tmp").write_text(
        fake_aws + "\n", encoding="utf-8"
    )
    (tmp_path / ".app.py.xyz.tmp").write_text(
        fake_aws + "\n", encoding="utf-8"
    )
    (tmp_path / "vanish.txt").write_text("clean\n", encoding="utf-8")

    real_open = Path.open

    def fake_open_missing(self: Path, mode: str = "r", *args: Any, **kwargs: Any) -> Any:
        if self.name == "vanish.txt" and "b" in mode:
            raise FileNotFoundError("removed concurrently")
        return real_open(self, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", fake_open_missing)
    res_ok = run_safety_scan(tmp_path, _default_config())
    assert res_ok.status == "pass"

    def fake_open_perm(self: Path, mode: str = "r", *args: Any, **kwargs: Any) -> Any:
        if self.name == "vanish.txt" and "b" in mode:
            raise PermissionError("access denied")
        return real_open(self, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", fake_open_perm)
    res_err = run_safety_scan(tmp_path, _default_config())
    assert res_err.status == "error"
    assert res_err.findings[0].rule == "safety-error"
