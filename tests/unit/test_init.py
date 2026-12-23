"""End-to-end and edge-case tests for `vibe init`."""

import json
import os
import subprocess
from pathlib import Path

import pytest

from vibe.assets import CORE_INIT_TEMPLATES, DOCS_EMPTY_DIRS, INIT_TEMPLATES
from vibe.cli import main
from vibe.cli.init_cmd import run_init
from vibe.core import (
    CONFIG_FILENAME,
    FENCE_END,
    FENCE_START,
    MANIFEST_FILENAME,
    STATE_DIR,
    ConfigError,
    ExitCode,
    GitError,
    SafetyError,
    get_hooks_path,
    load_config,
    run_git,
)
from vibe.core.git_utils import resolve_git_path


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


def _git_status_porcelain(repo_dir: Path) -> str:
    proc = run_git(repo_dir, ["status", "--porcelain"])
    assert proc.returncode == 0
    return proc.stdout.strip()


def test_init_local_scaffolds_only_vibe_dir_and_is_idempotent(tmp_path: Path) -> None:
    _git_init(tmp_path)

    code, results = run_init(tmp_path, local=True)
    assert code == ExitCode.PASS
    assert [entry.name for entry in tmp_path.iterdir() if entry.name != ".git"] == [STATE_DIR]
    assert sorted(entry.name for entry in (tmp_path / STATE_DIR).iterdir()) == [
        ".gitignore",
        MANIFEST_FILENAME,
        CONFIG_FILENAME,
    ]
    assert not (tmp_path / "AGENTS.md").exists()
    assert not (tmp_path / CONFIG_FILENAME).exists()
    assert not (tmp_path / ".githooks").exists()

    exclude_path = resolve_git_path(tmp_path, "info/exclude")
    exclude_text = exclude_path.read_text(encoding="utf-8")
    assert exclude_text.splitlines().count(f"{STATE_DIR}/") == 1
    assert _git_status_porcelain(tmp_path) == ""

    manifest = json.loads((tmp_path / STATE_DIR / MANIFEST_FILENAME).read_text(encoding="utf-8"))
    assert f"{STATE_DIR}/{CONFIG_FILENAME}" not in manifest["files"]
    assert f"{STATE_DIR}/.gitignore" in manifest["files"]

    hooks_gate = next(r for r in results if r.id == "hooks")
    assert hooks_gate.status == "skip"
    assert hooks_gate.findings[0].rule == "hooks-local-manual"
    assert "vibe check --stage fast" in (hooks_gate.findings[0].fix or "")

    cfg = load_config(tmp_path)
    assert cfg.source_path == f"{STATE_DIR}/{CONFIG_FILENAME}"

    local_cfg = tmp_path / STATE_DIR / CONFIG_FILENAME
    custom_cfg = "version = 1\n# local custom\n"
    local_cfg.write_text(custom_cfg, encoding="utf-8")

    code2, results2 = run_init(tmp_path, local=True)
    assert code2 == ExitCode.PASS
    assert local_cfg.read_text(encoding="utf-8") == custom_cfg
    assert exclude_path.read_text(encoding="utf-8").splitlines().count(f"{STATE_DIR}/") == 1
    assert _git_status_porcelain(tmp_path) == ""
    files_gate = next(r for r in results2 if r.id == "files")
    assert files_gate.status == "skip"
    assert files_gate.findings[0].path == f"{STATE_DIR}/{CONFIG_FILENAME}"


def test_init_local_linked_worktree_uses_git_path(tmp_path: Path) -> None:
    main_repo = tmp_path / "main"
    wt_repo = tmp_path / "worktree"
    main_repo.mkdir()
    _git_init(main_repo)
    assert run_git(main_repo, ["config", "user.email", "test@example.com"]).returncode == 0
    assert run_git(main_repo, ["config", "user.name", "Tester"]).returncode == 0
    assert run_git(main_repo, ["commit", "--allow-empty", "-m", "init"]).returncode == 0
    assert run_git(main_repo, ["worktree", "add", str(wt_repo), "-b", "wt"]).returncode == 0

    code, _ = run_init(wt_repo, local=True)
    assert code == ExitCode.PASS

    exclude_path = resolve_git_path(wt_repo, "info/exclude")
    assert exclude_path.read_text(encoding="utf-8").splitlines().count(f"{STATE_DIR}/") == 1
    assert _git_status_porcelain(wt_repo) == ""
    assert _git_status_porcelain(main_repo) == ""


def test_init_local_dry_run_makes_no_mutations(tmp_path: Path) -> None:
    _git_init(tmp_path)
    exclude_path = resolve_git_path(tmp_path, "info/exclude")
    existed_before = exclude_path.exists()
    before_text = exclude_path.read_text(encoding="utf-8") if existed_before else None

    code, _ = run_init(tmp_path, local=True, dry_run=True)
    assert code == ExitCode.PASS
    assert [entry.name for entry in tmp_path.iterdir()] == [".git"]
    assert exclude_path.exists() == existed_before
    if before_text is not None:
        assert exclude_path.read_text(encoding="utf-8") == before_text
        assert f"{STATE_DIR}/" not in before_text.splitlines()


def test_init_local_rejects_incompatible_flags_and_non_git(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git_init(repo)
    with pytest.raises(ConfigError):
        run_init(repo, local=True, with_docs=True)
    with pytest.raises(ConfigError):
        run_init(repo, local=True, install_hooks=True)
    assert [entry.name for entry in repo.iterdir()] == [".git"]

    non_git = tmp_path / "non_git"
    non_git.mkdir()
    with pytest.raises(GitError):
        run_init(non_git, local=True)
    assert list(non_git.iterdir()) == []


def test_init_local_refuses_symlink_and_hardlink_exclude(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _git_init(tmp_path)
    exclude_path = resolve_git_path(tmp_path, "info/exclude")
    exclude_path.parent.mkdir(parents=True, exist_ok=True)
    exclude_path.write_text("# existing\n", encoding="utf-8")

    link_copy = tmp_path / "exclude_link"
    os.link(exclude_path, link_copy)
    with pytest.raises(SafetyError):
        run_init(tmp_path, local=True)
    assert not (tmp_path / STATE_DIR).exists()
    link_copy.unlink()

    real_is_symlink = Path.is_symlink

    def fake_exclude_symlink(self: Path) -> bool:
        if self == exclude_path:
            return True
        return real_is_symlink(self)

    monkeypatch.setattr(Path, "is_symlink", fake_exclude_symlink)
    with pytest.raises(SafetyError):
        run_init(tmp_path, local=True)
    assert not (tmp_path / STATE_DIR).exists()


@pytest.mark.parametrize(
    "bad_rel",
    ["", " info/exclude", "info/exclude ", "info\\exclude", "../exclude", "-n", "a\x00b", "C:foo"],
)
def test_resolve_git_path_rejects_invalid_inputs(tmp_path: Path, bad_rel: str) -> None:
    _git_init(tmp_path)
    with pytest.raises(GitError):
        resolve_git_path(tmp_path, bad_rel)


def test_init_install_hooks_guards_existing_hooks_path_and_pre_commit(
    tmp_path: Path,
) -> None:
    repo_husky = tmp_path / "husky_repo"
    repo_husky.mkdir()
    _git_init(repo_husky)
    husky_dir = repo_husky / ".husky"
    husky_dir.mkdir()
    husky_hook = husky_dir / "pre-commit"
    husky_hook.write_text("#!/bin/sh\necho husky\n", encoding="utf-8")
    assert run_git(repo_husky, ["config", "core.hooksPath", ".husky"]).returncode == 0

    code, results = run_init(repo_husky, install_hooks=True)
    assert code == ExitCode.FAIL
    hooks_gate = next(r for r in results if r.id == "hooks")
    assert hooks_gate.status == "fail"
    assert hooks_gate.findings[0].rule == "hooks-conflict"
    assert "vibe check --stage fast" in (hooks_gate.findings[0].fix or "")
    assert get_hooks_path(repo_husky) == ".husky"
    assert husky_hook.read_text(encoding="utf-8") == "#!/bin/sh\necho husky\n"

    force_code, force_results = run_init(repo_husky, install_hooks=True, force=True)
    assert force_code == ExitCode.PASS
    assert next(r for r in force_results if r.id == "hooks").status == "pass"
    assert get_hooks_path(repo_husky) == ".githooks"
    assert husky_hook.read_text(encoding="utf-8") == "#!/bin/sh\necho husky\n"

    rerun_code, rerun_results = run_init(repo_husky, install_hooks=True)
    assert rerun_code == ExitCode.PASS
    assert next(r for r in rerun_results if r.id == "hooks").status == "pass"
    assert get_hooks_path(repo_husky) == ".githooks"

    repo_hook = tmp_path / "pre_commit_repo"
    repo_hook.mkdir()
    _git_init(repo_hook)
    pre_commit = resolve_git_path(repo_hook, "hooks/pre-commit")
    pre_commit.parent.mkdir(parents=True, exist_ok=True)
    pre_commit.write_text("#!/bin/sh\necho existing\n", encoding="utf-8")

    hook_code, hook_results = run_init(repo_hook, install_hooks=True)
    assert hook_code == ExitCode.FAIL
    hook_gate = next(r for r in hook_results if r.id == "hooks")
    assert hook_gate.status == "fail"
    assert hook_gate.findings[0].rule == "hooks-conflict"
    assert "vibe check --stage fast" in (hook_gate.findings[0].fix or "")
    assert get_hooks_path(repo_hook) is None
    assert pre_commit.read_text(encoding="utf-8") == "#!/bin/sh\necho existing\n"

    force_hook_code, _ = run_init(repo_hook, install_hooks=True, force=True)
    assert force_hook_code == ExitCode.PASS
    assert get_hooks_path(repo_hook) == ".githooks"
    assert pre_commit.read_text(encoding="utf-8") == "#!/bin/sh\necho existing\n"


def test_init_local_leading_space_exclude_and_empty_or_normalized_hooks_path(
    tmp_path: Path,
) -> None:
    repo = tmp_path / "space_exclude"
    repo.mkdir()
    _git_init(repo)
    exclude_path = resolve_git_path(repo, "info/exclude")
    exclude_path.parent.mkdir(parents=True, exist_ok=True)
    exclude_path.write_text("  .vibe/\n", encoding="utf-8", newline="\n")

    code, _ = run_init(repo, local=True)
    assert code == ExitCode.PASS
    assert "\n.vibe/\n" in exclude_path.read_text(encoding="utf-8")

    # Explicit empty core.hooksPath triggers hooks-conflict
    repo_empty = tmp_path / "empty_hooks"
    repo_empty.mkdir()
    _git_init(repo_empty)
    assert run_git(repo_empty, ["config", "core.hooksPath", ""]).returncode == 0
    empty_code, empty_results = run_init(repo_empty, install_hooks=True)
    assert empty_code == ExitCode.FAIL
    assert next(r for r in empty_results if r.id == "hooks").findings[0].rule == "hooks-conflict"

    # Normalized ".githooks/" is treated as idempotent match (no conflict)
    repo_norm = tmp_path / "norm_hooks"
    repo_norm.mkdir()
    _git_init(repo_norm)
    assert run_git(repo_norm, ["config", "core.hooksPath", ".githooks/"]).returncode == 0
    norm_code, norm_results = run_init(repo_norm, install_hooks=True)
    assert norm_code == ExitCode.PASS
    assert next(r for r in norm_results if r.id == "hooks").status == "pass"


def test_init_with_commit_hook_dry_run_local_reject_and_conflict_guard(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repo_dry = tmp_path / "dry_commit_hook"
    repo_dry.mkdir()
    _git_init(repo_dry)
    assert main(["init", "-C", str(repo_dry), "--with-commit-hook", "--dry-run"]) == 0
    capsys.readouterr()
    assert not (repo_dry / ".githooks" / "commit-msg").exists()

    repo = tmp_path / "commit_hook_repo"
    repo.mkdir()
    _git_init(repo)
    assert main(["init", "-C", str(repo), "--with-commit-hook"]) == 0
    capsys.readouterr()
    commit_msg_hook = repo / ".githooks" / "commit-msg"
    assert commit_msg_hook.is_file()
    hook_text = commit_msg_hook.read_text(encoding="utf-8")
    assert '--commit-msg-file="$1"' in hook_text
    assert "\r" not in hook_text
    manifest_data = json.loads(
        (repo / STATE_DIR / MANIFEST_FILENAME).read_text(encoding="utf-8")
    )
    assert ".githooks/commit-msg" in manifest_data["files"]

    # --local rejects --with-commit-hook with exit 2.
    repo_local = tmp_path / "local_commit_hook"
    repo_local.mkdir()
    _git_init(repo_local)
    assert main(["init", "-C", str(repo_local), "--local", "--with-commit-hook"]) == 2
    capsys.readouterr()
    assert not (repo_local / STATE_DIR).exists()

    # Existing hooks/commit-msg triggers hooks-conflict without --force.
    repo_conflict = tmp_path / "conflict_commit_hook"
    repo_conflict.mkdir()
    _git_init(repo_conflict)
    existing_hook = resolve_git_path(repo_conflict, "hooks/commit-msg")
    existing_hook.parent.mkdir(parents=True, exist_ok=True)
    existing_hook.write_text("#!/bin/sh\necho existing\n", encoding="utf-8")

    conflict_code, conflict_results = run_init(
        repo_conflict,
        install_hooks=True,
        with_commit_hook=True,
    )
    assert conflict_code == ExitCode.FAIL
    hooks_gate = next(r for r in conflict_results if r.id == "hooks")
    assert hooks_gate.status == "fail"
    assert hooks_gate.findings[0].rule == "hooks-conflict"
    assert hooks_gate.findings[0].path == "hooks/commit-msg"
    assert '--gate commit-check --commit-msg-file="$1"' in (hooks_gate.findings[0].fix or "")
    assert get_hooks_path(repo_conflict) is None
    assert existing_hook.read_text(encoding="utf-8") == "#!/bin/sh\necho existing\n"

    # Two-step init (--with-commit-hook then --install-hooks) still guards hooks/commit-msg.
    repo_two = tmp_path / "two_step_commit_hook"
    repo_two.mkdir()
    _git_init(repo_two)
    two_existing = resolve_git_path(repo_two, "hooks/commit-msg")
    two_existing.parent.mkdir(parents=True, exist_ok=True)
    two_existing.write_text("#!/bin/sh\necho existing\n", encoding="utf-8")
    step1_code, _ = run_init(repo_two, with_commit_hook=True)
    assert step1_code == ExitCode.PASS
    step2_code, step2_results = run_init(repo_two, install_hooks=True)
    assert step2_code == ExitCode.FAIL
    step2_gate = next(r for r in step2_results if r.id == "hooks")
    assert step2_gate.findings[0].rule == "hooks-conflict"
    assert step2_gate.findings[0].path == "hooks/commit-msg"
    assert get_hooks_path(repo_two) is None

    force_code, _ = run_init(
        repo_conflict,
        install_hooks=True,
        with_commit_hook=True,
        force=True,
    )
    assert force_code == ExitCode.PASS
    assert get_hooks_path(repo_conflict) == ".githooks"
    assert existing_hook.read_text(encoding="utf-8") == "#!/bin/sh\necho existing\n"
