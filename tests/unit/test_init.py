"""End-to-end and edge-case tests for `vibe init`."""

import json
import subprocess
from pathlib import Path

import pytest

from vibe.assets import CORE_INIT_TEMPLATES, DOCS_EMPTY_DIRS, INIT_TEMPLATES
from vibe.cli import main
from vibe.core import (
    CONFIG_FILENAME,
    FENCE_END,
    FENCE_START,
    MANIFEST_FILENAME,
    STATE_DIR,
    get_hooks_path,
)


def _git_init(repo_dir: Path) -> None:
    subprocess.run(["git", "init"], cwd=repo_dir, shell=False, check=True, capture_output=True)


def test_init_default_is_non_invasive_and_passes_doctor(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _git_init(tmp_path)

    init_code = main(["init", "-C", str(tmp_path)])
    init_out = capsys.readouterr().out
    assert init_code == 0
    assert "SUMMARY: PASS" in init_out
    assert not (tmp_path / "RULES.md").exists()
    assert not (tmp_path / "docs").exists()
    assert get_hooks_path(tmp_path) is None

    for spec in CORE_INIT_TEMPLATES:
        assert (tmp_path / spec.rel_path).is_file()
    assert (tmp_path / STATE_DIR / MANIFEST_FILENAME).is_file()

    doctor_code = main(["doctor", "-C", str(tmp_path)])
    doctor_out = capsys.readouterr().out
    assert doctor_code == 0
    assert "SUMMARY: PASS" in doctor_out


def test_init_with_docs_scaffolds_templates_and_passes_doctor(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _git_init(tmp_path)

    init_code = main(["init", "-C", str(tmp_path), "--with-docs"])
    init_out = capsys.readouterr().out
    assert init_code == 0
    assert "SUMMARY: PASS" in init_out
    assert not (tmp_path / "docs" / "README.md").exists()
    assert not (tmp_path / "docs" / "rfcs" / "parked").exists()
    assert get_hooks_path(tmp_path) is None

    for spec in INIT_TEMPLATES:
        assert (tmp_path / spec.rel_path).is_file()
    for rel_dir in DOCS_EMPTY_DIRS:
        assert (tmp_path / rel_dir).is_dir()
    assert (tmp_path / STATE_DIR / MANIFEST_FILENAME).is_file()

    doctor_code = main(["doctor", "-C", str(tmp_path)])
    doctor_out = capsys.readouterr().out
    assert doctor_code == 0
    assert "SUMMARY: PASS" in doctor_out


def test_init_dry_run_and_json_make_no_mutations(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _git_init(tmp_path)

    code = main(["init", "-C", str(tmp_path), "--dry-run", "--json", "--non-interactive"])
    captured = capsys.readouterr()
    assert code == 0
    assert captured.err == ""
    assert captured.out.isascii()

    lines = captured.out.strip().splitlines()
    assert len(lines) == 1
    payload = json.loads(lines[0])
    assert payload["schema_version"] == 1
    assert payload["status"] == "pass"
    assert payload["exit_code"] == 0
    assert payload["stage"] == "init"
    assert [gate["id"] for gate in payload["gates"]] == [
        "directories",
        "files",
        "manifest",
        "hooks",
    ]

    assert [entry.name for entry in tmp_path.iterdir()] == [".git"]
    assert get_hooks_path(tmp_path) is None


def test_init_rerun_preserves_user_edits_outside_agents_fence(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _git_init(tmp_path)
    assert main(["init", "-C", str(tmp_path)]) == 0
    capsys.readouterr()

    agents_path = tmp_path / "AGENTS.md"
    original = agents_path.read_text(encoding="utf-8")
    customized = "# User Header\n\n" + original.replace(
        "# Repository Agent Instructions",
        "# Stale Managed Body",
    ) + "\n# User Footer\n"
    agents_path.write_text(customized, encoding="utf-8")

    assert main(["init", "-C", str(tmp_path)]) == 0
    capsys.readouterr()

    updated = agents_path.read_text(encoding="utf-8")
    assert "# User Header" in updated
    assert "# User Footer" in updated
    assert "# Stale Managed Body" not in updated
    assert "# Repository Agent Instructions" in updated
    assert updated.count(FENCE_START) == 1
    assert updated.count(FENCE_END) == 1

    assert main(["doctor", "-C", str(tmp_path)]) == 0
    capsys.readouterr()


def test_init_skips_unmanaged_and_modified_core_file_until_force(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _git_init(tmp_path)
    config_path = tmp_path / CONFIG_FILENAME
    config_path.write_text("version = 1\n# custom\n", encoding="utf-8")

    assert main(["init", "-C", str(tmp_path)]) == 0
    out_unmanaged = capsys.readouterr().out
    assert f"[SKIP] files: Skipped modified or unmanaged file: {CONFIG_FILENAME}" in out_unmanaged
    assert config_path.read_text(encoding="utf-8") == "version = 1\n# custom\n"

    assert main(["init", "-C", str(tmp_path), "--force"]) == 0
    capsys.readouterr()
    assert "[commands]" in config_path.read_text(encoding="utf-8")
    assert main(["doctor", "-C", str(tmp_path)]) == 0
    capsys.readouterr()

    # Editing user-owned vibe.toml must not trigger manifest drift in doctor,
    # and re-running init without --force must preserve those edits.
    config_path.write_text("version = 1\n# edited\n", encoding="utf-8")
    assert main(["doctor", "-C", str(tmp_path)]) == 0
    capsys.readouterr()
    assert main(["init", "-C", str(tmp_path)]) == 0
    out_modified = capsys.readouterr().out
    assert f"[SKIP] files: Skipped modified or unmanaged file: {CONFIG_FILENAME}" in out_modified
    assert config_path.read_text(encoding="utf-8") == "version = 1\n# edited\n"
    assert main(["doctor", "-C", str(tmp_path)]) == 0
    capsys.readouterr()

    assert main(["init", "-C", str(tmp_path), "--force"]) == 0
    capsys.readouterr()
    assert "[commands]" in config_path.read_text(encoding="utf-8")
    assert main(["doctor", "-C", str(tmp_path)]) == 0
    capsys.readouterr()

    # Legacy manifests tracking vibe.toml must drop the entry on re-init without losing edits.
    manifest_path = tmp_path / STATE_DIR / MANIFEST_FILENAME
    legacy = json.loads(manifest_path.read_text(encoding="utf-8"))
    legacy["files"][CONFIG_FILENAME] = "0" * 64
    manifest_path.write_text(json.dumps(legacy, indent=2) + "\n", encoding="utf-8")
    config_path.write_text("version = 1\n# legacy edited\n", encoding="utf-8")
    assert main(["init", "-C", str(tmp_path)]) == 0
    capsys.readouterr()
    assert config_path.read_text(encoding="utf-8") == "version = 1\n# legacy edited\n"
    updated_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert CONFIG_FILENAME not in updated_manifest["files"]
    assert main(["doctor", "-C", str(tmp_path)]) == 0
    capsys.readouterr()

    # Modifying a Vibe-managed file (pre-commit hook) must still fail doctor until --force.
    hook_path = tmp_path / ".githooks" / "pre-commit"
    hook_path.write_text("#!/usr/bin/env sh\n# edited\n", encoding="utf-8")
    assert main(["init", "-C", str(tmp_path)]) == 0
    out_hook = capsys.readouterr().out
    assert "[SKIP] files: Skipped modified or unmanaged file: .githooks/pre-commit" in out_hook
    assert main(["doctor", "-C", str(tmp_path)]) == 1
    capsys.readouterr()

    assert main(["init", "-C", str(tmp_path), "--force"]) == 0
    capsys.readouterr()
    assert main(["doctor", "-C", str(tmp_path)]) == 0
    capsys.readouterr()


def test_init_with_docs_skips_unmanaged_rules_until_force(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _git_init(tmp_path)
    rules_path = tmp_path / "RULES.md"
    rules_path.write_text("# Custom Unmanaged Rules\n", encoding="utf-8")

    assert main(["init", "-C", str(tmp_path), "--with-docs"]) == 0
    out_unmanaged = capsys.readouterr().out
    assert "[SKIP] files: Skipped modified or unmanaged file: RULES.md" in out_unmanaged
    assert rules_path.read_text(encoding="utf-8") == "# Custom Unmanaged Rules\n"

    assert main(["init", "-C", str(tmp_path), "--with-docs", "--force"]) == 0
    capsys.readouterr()
    assert "# Mandatory Repository Rules" in rules_path.read_text(encoding="utf-8")
    assert main(["doctor", "-C", str(tmp_path)]) == 0
    capsys.readouterr()


@pytest.mark.parametrize(
    "broken_agents",
    [
        f"{FENCE_START}\norphan start\n",
        f"orphan end\n{FENCE_END}\n",
        f"{FENCE_START}\n{FENCE_START}\n{FENCE_END}\n",
    ],
)
@pytest.mark.parametrize("extra_flags", [[], ["--force"], ["--dry-run"]])
def test_init_damaged_agents_fence_fails_closed_without_writes(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    broken_agents: str,
    extra_flags: list[str],
) -> None:
    _git_init(tmp_path)
    (tmp_path / "AGENTS.md").write_text(broken_agents, encoding="utf-8")

    code = main(["init", "-C", str(tmp_path), *extra_flags])
    err = capsys.readouterr().err
    assert code == 2
    assert "[ERR]" in err
    assert not (tmp_path / CONFIG_FILENAME).exists()
    assert not (tmp_path / STATE_DIR / MANIFEST_FILENAME).exists()


def test_init_install_hooks_behavior_and_non_git_error(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    non_git = tmp_path / "non_git"
    non_git.mkdir()
    assert main(["init", "-C", str(non_git), "--install-hooks"]) == 2
    err = capsys.readouterr().err
    assert "[ERR]" in err
    assert list(non_git.iterdir()) == []

    repo = tmp_path / "repo"
    repo.mkdir()
    _git_init(repo)
    assert main(["init", "-C", str(repo)]) == 0
    capsys.readouterr()
    assert get_hooks_path(repo) is None

    assert main(["init", "-C", str(repo), "--install-hooks"]) == 0
    capsys.readouterr()
    assert get_hooks_path(repo) == ".githooks"

    assert main(["doctor", "-C", str(repo)]) == 0
    doctor_out = capsys.readouterr().out
    assert "[PASS] hooks" in doctor_out


@pytest.mark.parametrize("symlink_name", [CONFIG_FILENAME, MANIFEST_FILENAME])
def test_init_refuses_symlinks_without_mutations(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    symlink_name: str,
) -> None:
    _git_init(tmp_path)
    real_is_symlink = Path.is_symlink

    def fake_is_symlink(self: Path) -> bool:
        if self.name == symlink_name:
            return True
        return real_is_symlink(self)

    monkeypatch.setattr(Path, "is_symlink", fake_is_symlink)
    code = main(["init", "-C", str(tmp_path)])
    err = capsys.readouterr().err
    assert code == 2
    assert "[ERR]" in err
    assert not (tmp_path / "AGENTS.md").exists()
    assert not (tmp_path / STATE_DIR / MANIFEST_FILENAME).exists()


def test_init_corrupt_manifest_fails_without_force_and_recovers_with_force(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _git_init(tmp_path)
    manifest_dir = tmp_path / STATE_DIR
    manifest_dir.mkdir()
    (manifest_dir / MANIFEST_FILENAME).write_text("{corrupt json", encoding="utf-8")

    assert main(["init", "-C", str(tmp_path)]) == 2
    err = capsys.readouterr().err
    assert "[ERR]" in err
    assert not (tmp_path / "AGENTS.md").exists()

    assert main(["init", "-C", str(tmp_path), "--force"]) == 0
    capsys.readouterr()
    assert main(["doctor", "-C", str(tmp_path)]) == 0
    capsys.readouterr()


@pytest.mark.parametrize("bad_rel_path", ["dir\\AGENTS.md", "../escape"])
def test_init_manifest_invalid_path_fails_before_writes(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    bad_rel_path: str,
) -> None:
    _git_init(tmp_path)
    manifest_dir = tmp_path / STATE_DIR
    manifest_dir.mkdir()
    (manifest_dir / MANIFEST_FILENAME).write_text(
        json.dumps({"schema_version": 1, "files": {bad_rel_path: "a" * 64}}),
        encoding="utf-8",
    )

    code = main(["init", "-C", str(tmp_path)])
    err = capsys.readouterr().err
    assert code == 2
    assert "[ERR]" in err
    assert not (tmp_path / "AGENTS.md").exists()
    assert not (tmp_path / CONFIG_FILENAME).exists()


def test_init_refuses_home_and_filesystem_root(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fs_root = Path(tmp_path.anchor)
    assert main(["init", "-C", str(fs_root)]) == 2
    err_root = capsys.readouterr().err
    assert "[ERR]" in err_root
    assert "home or filesystem root" in err_root

    def _fake_home() -> Path:
        return tmp_path

    monkeypatch.setattr(Path, "home", _fake_home)
    assert main(["init", "-C", str(tmp_path)]) == 2
    err_home = capsys.readouterr().err
    assert "[ERR]" in err_home
    assert "home or filesystem root" in err_home
    assert list(tmp_path.iterdir()) == []
