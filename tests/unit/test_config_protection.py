"""Unit tests for vibe.gates.config_protection."""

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
from vibe.core.config import RatchetRule
from vibe.gates.config_protection import run_config_protection


def _config(
    protected_configs: tuple[str, ...] | None = None,
    *,
    ratchets: tuple[RatchetRule, ...] = (),
    source_path: str = "vibe.toml",
) -> VibeConfig:
    gates = (
        GatesConfig(ratchets=ratchets)
        if protected_configs is None
        else GatesConfig(protected_configs=protected_configs, ratchets=ratchets)
    )
    return VibeConfig(
        version=1,
        repo=RepoConfig(),
        paths=PathsConfig(),
        gates=gates,
        commands=CommandsConfig(),
        source_path=source_path,
    )


def _git(repo_root: Path, *args: str) -> None:
    subprocess.run(
        ["git", *args],
        cwd=repo_root,
        shell=False,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def _init_repo(repo_root: Path) -> None:
    _git(repo_root, "init")
    _git(repo_root, "config", "user.name", "Test User")
    _git(repo_root, "config", "user.email", "test@example.com")


def _commit_all(repo_root: Path, message: str) -> None:
    _git(repo_root, "add", ".")
    _git(repo_root, "commit", "-m", message)


def test_config_protection_allows_added_and_untracked_configs(tmp_path: Path) -> None:
    _init_repo(tmp_path)
    (tmp_path / "README.md").write_text("init\n", encoding="utf-8")
    _commit_all(tmp_path, "initial")

    (tmp_path / "tach.toml").write_text("source_roots = ['src']\n", encoding="utf-8")
    _git(tmp_path, "add", "tach.toml")
    (tmp_path / "vibe.toml").write_text("version = 1\n", encoding="utf-8")

    result = run_config_protection(
        tmp_path,
        _config(("vibe.toml", ".githooks/*", "tach.toml")),
    )

    assert result.id == "config-protection"
    assert result.status == "pass"
    assert result.findings == ()


def test_config_protection_allows_modified_config_with_override(tmp_path: Path) -> None:
    _init_repo(tmp_path)
    (tmp_path / "vibe.toml").write_text("version = 1\n", encoding="utf-8")
    _commit_all(tmp_path, "initial")

    (tmp_path / "vibe.toml").write_text("version = 2\n", encoding="utf-8")

    result = run_config_protection(tmp_path, _config(), allow_config_change=True)

    assert result.status == "pass"
    assert result.findings == ()


def test_config_protection_allows_modified_non_protected_file(tmp_path: Path) -> None:
    _init_repo(tmp_path)
    (tmp_path / "vibe.toml").write_text("version = 1\n", encoding="utf-8")
    (tmp_path / "app.py").write_text("x = 1\n", encoding="utf-8")
    _commit_all(tmp_path, "initial")

    (tmp_path / "app.py").write_text("x = 2\n", encoding="utf-8")

    result = run_config_protection(tmp_path, _config())

    assert result.status == "pass"
    assert result.findings == ()


def test_config_protection_blocks_modified_vibe_toml(tmp_path: Path) -> None:
    _init_repo(tmp_path)
    (tmp_path / "vibe.toml").write_text("version = 1\n", encoding="utf-8")
    _commit_all(tmp_path, "initial")

    (tmp_path / "vibe.toml").write_text("version = 2\n", encoding="utf-8")

    result = run_config_protection(tmp_path, _config())

    assert result.status == "fail"
    assert len(result.findings) == 1
    finding = result.findings[0]
    assert finding.path == "vibe.toml"
    assert finding.line is None
    assert finding.rule == "protected-config-changed"
    assert finding.message == "Protected config modified (M)"
    assert finding.fix == "Revert or pass --allow-config-change"


def test_config_protection_blocks_deleted_hook_and_matches_backslash_pattern(
    tmp_path: Path,
) -> None:
    _init_repo(tmp_path)
    hooks_dir = tmp_path / ".githooks"
    hooks_dir.mkdir()
    (hooks_dir / "pre-commit").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    _commit_all(tmp_path, "initial")

    (hooks_dir / "pre-commit").unlink()

    result = run_config_protection(tmp_path, _config((r".githooks\*",)))

    assert result.status == "fail"
    assert len(result.findings) == 1
    finding = result.findings[0]
    assert finding.path == ".githooks/pre-commit"
    assert finding.line is None
    assert finding.rule == "protected-config-changed"
    assert finding.message == "Protected config modified (D)"
    assert finding.fix == "Revert or pass --allow-config-change"


def test_config_protection_blocks_renamed_tach_toml(tmp_path: Path) -> None:
    _init_repo(tmp_path)
    (tmp_path / "tach.toml").write_text("source_roots = ['src']\n", encoding="utf-8")
    _commit_all(tmp_path, "initial")

    _git(tmp_path, "mv", "tach.toml", "tach.toml.bak")

    result = run_config_protection(tmp_path, _config(("vibe.toml", "tach.toml")))

    assert result.status == "fail"
    assert len(result.findings) == 1
    finding = result.findings[0]
    assert finding.path == "tach.toml"
    assert finding.line is None
    assert finding.rule == "protected-config-changed"
    assert finding.message == "Protected config modified (R)"
    assert finding.fix == "Revert or pass --allow-config-change"


@pytest.mark.parametrize("allow_config_change", [False, True])
def test_config_protection_errors_on_invalid_base_ref(
    tmp_path: Path, allow_config_change: bool
) -> None:
    _init_repo(tmp_path)
    (tmp_path / "vibe.toml").write_text("version = 1\n", encoding="utf-8")
    _commit_all(tmp_path, "initial")

    result = run_config_protection(
        tmp_path,
        _config(),
        base="nonexistent-ref",
        allow_config_change=allow_config_change,
    )

    assert result.status == "error"
    assert len(result.findings) == 1
    finding = result.findings[0]
    assert finding.path is None
    assert finding.line is None
    assert finding.rule == "config-protection-error"


def test_config_protection_errors_on_non_git_directory(tmp_path: Path) -> None:
    result = run_config_protection(tmp_path, _config())

    assert result.status == "error"
    assert len(result.findings) == 1
    finding = result.findings[0]
    assert finding.path is None
    assert finding.line is None
    assert finding.rule == "config-protection-error"


@pytest.mark.parametrize("upper_name", ["VIBE.TOML", "Tach.toml"])
def test_config_protection_matches_case_insensitively(
    tmp_path: Path,
    upper_name: str,
) -> None:
    _init_repo(tmp_path)
    (tmp_path / upper_name).write_text("version = 1\n", encoding="utf-8")
    _commit_all(tmp_path, "initial")

    (tmp_path / upper_name).write_text("version = 2\n", encoding="utf-8")

    result = run_config_protection(tmp_path, _config(("vibe.toml", "tach.toml")))

    assert result.status == "fail"
    assert len(result.findings) == 1
    assert result.findings[0].path == upper_name
    assert result.findings[0].rule == "protected-config-changed"


def test_config_protection_propagates_hardlink_safety_error(tmp_path: Path) -> None:
    import os

    _init_repo(tmp_path)
    (tmp_path / "vibe.toml").write_text("version = 1\n", encoding="utf-8")
    _commit_all(tmp_path, "initial")
    (tmp_path / "vibe.toml").write_text("version = 2\n", encoding="utf-8")
    link = tmp_path / "vibe_link.toml"
    os.link(tmp_path / "vibe.toml", link)
    try:
        result = run_config_protection(tmp_path, _config())
    finally:
        link.unlink(missing_ok=True)

    assert result.status == "error"
    assert len(result.findings) == 1
    assert result.findings[0].rule == "config-protection-error"


def test_config_protection_allows_ratchet_tightening_and_blocks_mixed_or_loosen(
    tmp_path: Path,
) -> None:
    _init_repo(tmp_path)
    (tmp_path / "ruff.toml").write_text("line_length = 100\nmin_cov = 80\n", encoding="utf-8")
    _commit_all(tmp_path, "initial")
    cfg = _config(
        ("vibe.toml", "ruff.toml"),
        ratchets=(RatchetRule("cov", "ruff.toml", r"min_cov\s*=\s*([0-9]+)", "min"),),
    )

    (tmp_path / "ruff.toml").write_text("line_length = 100\nmin_cov = 85\n", encoding="utf-8")
    tightened = run_config_protection(tmp_path, cfg)
    assert tightened.status == "pass"
    assert tightened.findings == ()

    (tmp_path / "ruff.toml").write_text("line_length = 120\nmin_cov = 85\n", encoding="utf-8")
    mixed = run_config_protection(tmp_path, cfg)
    assert mixed.status == "fail"
    assert mixed.findings[0].rule == "protected-config-changed"

    (tmp_path / "ruff.toml").write_text("line_length = 100\nmin_cov = 75\n", encoding="utf-8")
    loosened = run_config_protection(tmp_path, cfg)
    assert loosened.status == "fail"
    assert loosened.findings[0].rule == "protected-config-changed"

    _git(tmp_path, "mv", "ruff.toml", "ruff.toml.bak")
    renamed = run_config_protection(tmp_path, cfg)
    assert renamed.status == "fail"
    assert renamed.findings[0].rule == "protected-config-changed"


def test_config_protection_allows_exception_deletion_only_in_vibe_toml(tmp_path: Path) -> None:
    _init_repo(tmp_path)
    (tmp_path / "vibe.toml").write_text(
        "version = 1\n\n"
        "[gates]\n"
        'protected_configs = ["vibe.toml"]\n\n'
        "[[gates.exceptions]]\n"
        'id = "e1"\nowner = "team"\nreason = "temp"\nexpiry = "2026-12-31"\n',
        encoding="utf-8",
    )
    _commit_all(tmp_path, "initial")
    cfg = _config(("vibe.toml",))

    (tmp_path / "vibe.toml").write_text(
        'version = 1\n\n[gates]\nprotected_configs = ["vibe.toml"]\n',
        encoding="utf-8",
    )
    deleted_exc = run_config_protection(tmp_path, cfg)
    assert deleted_exc.status == "pass"
    assert deleted_exc.findings == ()

    (tmp_path / "vibe.toml").write_text(
        'version = 1\n\n[gates]\nprotected_configs = ["other.toml"]\n',
        encoding="utf-8",
    )
    mixed = run_config_protection(tmp_path, cfg)
    assert mixed.status == "fail"
    assert mixed.findings[0].rule == "protected-config-changed"

    (tmp_path / "vibe.toml").unlink()
    deleted_file = run_config_protection(tmp_path, cfg)
    assert deleted_file.status == "fail"
    assert deleted_file.findings[0].rule == "protected-config-changed"
