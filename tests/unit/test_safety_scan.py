"""Unit tests for vibe.gates.safety_scan."""

import json
import subprocess
from pathlib import Path

import pytest

from vibe.core import (
    CommandsConfig,
    GatesConfig,
    PathsConfig,
    RepoConfig,
    VibeConfig,
)
from vibe.gates.safety_scan import run_safety_scan


def _default_config() -> VibeConfig:
    return VibeConfig(
        version=1,
        repo=RepoConfig(),
        paths=PathsConfig(),
        gates=GatesConfig(),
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


def test_safety_scan_passes_clean_files_example_ignored_binary_and_leading_bom(
    tmp_path: Path,
) -> None:
    _init_git_repo(tmp_path)
    (tmp_path / ".gitignore").write_text(".env\n", encoding="utf-8")
    (tmp_path / ".env").write_text("SECRET_TOKEN=ignored-value\n", encoding="utf-8")
    (tmp_path / ".env.example").write_text("API_KEY=replace-me\n", encoding="utf-8")
    (tmp_path / "app.py").write_text("def add(a: int, b: int) -> int:\n    return a + b\n", "utf-8")
    (tmp_path / "bom.txt").write_bytes(b"\xef\xbb\xbfhello\n")
    fake_aws = "AKIA" + "0123456789ABCDEF"
    (tmp_path / "data.bin").write_bytes(b"hdr\x00" + fake_aws.encode("ascii"))

    result = run_safety_scan(tmp_path, _default_config())

    assert result.id == "safety-scan"
    assert result.status == "pass"
    assert result.findings == ()


@pytest.mark.parametrize("filename", [".env", ".env.local", "server.key", "cert.pem"])
def test_safety_scan_flags_sensitive_files_without_reading_body(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, filename: str
) -> None:
    _init_git_repo(tmp_path)
    target = tmp_path / filename
    sentinel = "SUPER_SECRET_BODY_" + "987654"
    target.write_text(f"TOKEN={sentinel}\n", encoding="utf-8")

    original_read_bytes = Path.read_bytes

    def guarded_read_bytes(self: Path) -> bytes:
        if self.name == filename:
            raise AssertionError(f"Sensitive file {self} must not be read")
        return original_read_bytes(self)

    monkeypatch.setattr(Path, "read_bytes", guarded_read_bytes)

    result = run_safety_scan(tmp_path, _default_config())

    assert result.status == "fail"
    assert len(result.findings) == 1
    finding = result.findings[0]
    assert finding.path == filename
    assert finding.line is None
    assert finding.rule == "sensitive-file"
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
    assert len(result.findings) == 1
    finding = result.findings[0]
    assert finding.path == "config.py"
    assert finding.line == 2
    assert finding.rule == rule_id

    serialized = json.dumps(result.to_dict())
    for text in (finding.message, finding.fix or "", serialized):
        assert secret not in text
        for marker in markers:
            assert marker not in text


@pytest.mark.parametrize("char", ["\u200b", "\u202e", "\u2066", "\ufeff"])
def test_safety_scan_detects_hidden_and_bidi_unicode(tmp_path: Path, char: str) -> None:
    _init_git_repo(tmp_path)
    (tmp_path / "note.txt").write_text(f"clean line\nprefix{char}suffix\n", encoding="utf-8")

    result = run_safety_scan(tmp_path, _default_config())

    assert result.status == "fail"
    assert len(result.findings) == 1
    finding = result.findings[0]
    assert finding.path == "note.txt"
    assert finding.line == 2
    assert finding.rule == "hidden-unicode"
    serialized = json.dumps(result.to_dict(), ensure_ascii=False)
    assert char not in serialized
    assert f"\\u{ord(char):04x}" not in serialized.lower()
    assert "prefix" not in serialized
    assert "suffix" not in serialized


def test_safety_scan_deduplicates_same_rule_per_line(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    aws_one = "AKIA" + "0123456789ABCDEF"
    aws_two = "ASIA" + "FEDCBA9876543210"
    (tmp_path / "dup.py").write_text(f"keys = ('{aws_one}', '{aws_two}')\n", encoding="utf-8")

    result = run_safety_scan(tmp_path, _default_config())

    assert result.status == "fail"
    assert len(result.findings) == 1
    assert result.findings[0].rule == "secret-aws-key"
    assert result.findings[0].line == 1


def test_safety_scan_returns_error_for_non_git_directory(tmp_path: Path) -> None:
    result = run_safety_scan(tmp_path, _default_config())

    assert result.status == "error"
    assert len(result.findings) == 1
    assert result.findings[0].rule == "safety-scan-error"
    assert result.findings[0].path is None
    assert result.findings[0].line is None


def test_safety_scan_returns_error_for_symlinked_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _init_git_repo(tmp_path)
    (tmp_path / "linked.txt").write_text("hello\n", encoding="utf-8")

    original_is_symlink = Path.is_symlink

    def fake_is_symlink(self: Path) -> bool:
        if self.name == "linked.txt":
            return True
        return original_is_symlink(self)

    monkeypatch.setattr(Path, "is_symlink", fake_is_symlink)

    result = run_safety_scan(tmp_path, _default_config())

    assert result.status == "error"
    assert len(result.findings) == 1
    assert result.findings[0].rule == "safety-scan-error"


@pytest.mark.parametrize(
    "char",
    ["\U000e0041", "\U000e0100", "\u2060", "\u00ad", "\u180e", "\u3164", "\u200e", "\u2061"],
)
def test_safety_scan_flags_extended_hidden_unicode_without_echoing(
    tmp_path: Path,
    char: str,
) -> None:
    _init_git_repo(tmp_path)
    (tmp_path / "smuggled.md").write_text(f"ok{char}sentinel_payload_99\n", encoding="utf-8")

    result = run_safety_scan(tmp_path, _default_config())

    assert result.status == "fail"
    assert any(f.path == "smuggled.md" and f.rule == "hidden-unicode" for f in result.findings)
    serialized = json.dumps(result.to_dict(), ensure_ascii=False)
    assert char not in serialized
    assert "sentinel_payload_99" not in serialized


def test_safety_scan_allows_emoji_variation_selector_fe0f(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    (tmp_path / "ui.md").write_text("heart \u2764\ufe0f ok\n", encoding="utf-8")

    result = run_safety_scan(tmp_path, _default_config())

    assert result.status == "pass"
    assert result.findings == ()
