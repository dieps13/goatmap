"""Unit tests for vibe.gates.safety_scan."""

import json
import subprocess
from pathlib import Path

import pytest

from vibe.core import (
    BudgetsConfig,
    CommandsConfig,
    DagConfig,
    ProtectedConfig,
    TmpConfig,
    VibeConfig,
)
from vibe.gates.safety_scan import run_safety_scan


def _default_config() -> VibeConfig:
    return VibeConfig(
        version=2,
        budgets=BudgetsConfig(),
        dag=DagConfig(),
        protected=ProtectedConfig(),
        tmp=TmpConfig(),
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
    (tmp_path / ".gitignore").write_text(".env\nvibe/tmp/\n", encoding="utf-8")
    (tmp_path / ".env").write_text("SECRET_TOKEN=ignored-value\n", encoding="utf-8")
    (tmp_path / ".env.example").write_text("API_KEY=replace-me\n", encoding="utf-8")
    (tmp_path / "app.py").write_text("def add(a: int, b: int) -> int:\n    return a + b\n", "utf-8")
    (tmp_path / "bom.txt").write_bytes(b"\xef\xbb\xbfhello\n")
    fake_aws = "AKIA" + "0123456789ABCDEF"
    (tmp_path / "data.bin").write_bytes(b"hdr\x00" + fake_aws.encode("ascii"))
    tmp_logs = tmp_path / "vibe" / "tmp" / "logs"
    tmp_logs.mkdir(parents=True)
    (tmp_logs / "run.log").write_text(fake_aws + "\n", encoding="utf-8")

    result = run_safety_scan(tmp_path, _default_config())
    assert result.id == "safety"
    assert result.status == "pass"
    assert result.findings == ()


def test_safety_scan_scans_local_excluded_vibe_files(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    exclude = tmp_path / ".git" / "info" / "exclude"
    exclude.write_text("vibe/\n", encoding="utf-8")
    note = tmp_path / "vibe" / "works" / "build" / "2026-12-24-demo" / "plan.md"
    note.parent.mkdir(parents=True)
    secret = "AKIA" + "0123456789ABCDEF"
    note.write_text(f"# Plan\ntoken = '{secret}'\n", encoding="utf-8")

    result = run_safety_scan(tmp_path, _default_config())
    assert result.status == "fail"
    assert result.findings[0].path == "vibe/works/build/2026-12-24-demo/plan.md"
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
