"""End-to-end tests for Vibe v2 CLI (init, status, check)."""

import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from vibe.cli import build_parser, main


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=repo,
        shell=False,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def _init_git_repo(repo: Path) -> None:
    _git(repo, "init")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test User")


def _run_vibe(capsys: pytest.CaptureFixture[str], argv: list[str]) -> tuple[int, str, str]:
    code = main(argv)
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_version_and_exact_three_command_surface(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _err = _run_vibe(capsys, ["--version"])
    assert code == 0
    assert out.strip() == "vibe 0.2.0"

    help_text = build_parser().format_help()
    assert "{init,status,check}" in help_text
    for removed in ("doctor", "map", "memory"):
        assert f" {removed}," not in help_text
        assert f",{removed}" not in help_text

    # Unknown subcommand exits 2
    bad_code, _bad_out, bad_err = _run_vibe(capsys, ["doctor"])
    assert bad_code == 2
    assert "[ERR]" in bad_err


def test_v2_default_workflow_init_check_status_and_violations(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repo = tmp_path / "app"
    repo.mkdir()
    _init_git_repo(repo)
    (repo / "src").mkdir()
    (repo / "src" / "main.py").write_text("def start_app() -> None:\n    pass\n", encoding="utf-8")

    # Dry-run writes nothing
    dry_code, dry_out, _ = _run_vibe(capsys, ["-C", str(repo), "init", "--dry-run"])
    assert dry_code == 0
    assert not (repo / "vibe").exists()
    assert not (repo / "AGENTS.md").exists()
    assert "SUMMARY: PASS" in dry_out

    # Full init scaffolds complete v2 Markdown layout and installs hooks
    init_code, _init_out, _ = _run_vibe(capsys, ["-C", str(repo), "init"])
    assert init_code == 0
    assert (repo / "README.md").is_file()
    assert (repo / "AGENTS.md").is_file()
    assert (repo / "vibe" / "config.toml").is_file()
    assert (repo / "vibe" / "RULES.md").is_file()
    assert (repo / "vibe" / "PROCESS.md").is_file()
    assert (repo / "vibe" / "TERMS.md").is_file()
    assert (repo / "vibe" / "docs" / "stds" / "commit.md").is_file()
    assert (repo / "vibe" / "docs" / "rfcs" / "open").is_dir()
    assert (repo / "vibe" / "works" / "build").is_dir()
    assert (repo / "vibe" / "tmp" / "logs").is_dir()
    assert (repo / ".githooks" / "pre-commit").is_file()
    assert _git(repo, "config", "--get", "core.hooksPath").stdout.strip() == ".githooks"

    # Initial check (fast and full) and status pass
    chk_fast, _, _ = _run_vibe(capsys, ["-C", str(repo), "check", "--fast"])
    assert chk_fast == 0
    chk_full, _, _ = _run_vibe(capsys, ["-C", str(repo), "check"])
    assert chk_full == 0
    st_code, st_out, _ = _run_vibe(capsys, ["-C", str(repo), "status", "--map"])
    assert st_code == 0
    assert "HEALTH:" in st_out
    assert "REPO:" in st_out
    assert "WORKS:" in st_out
    assert "src/main.py: start_app" in st_out

    # Commit scaffolded baseline (--no-verify because temp repo has no local .venv)
    _git(repo, "add", ".")
    _git(repo, "commit", "--no-verify", "-m", "chore: init vibe v2")
    head_sha = _git(repo, "rev-parse", "--short", "HEAD").stdout.strip()

    # Add build + debug works and inspect derived statuses
    build_dir = repo / "vibe" / "works" / "build" / "2026-12-24-done"
    (build_dir / "runs").mkdir(parents=True)
    plan_bytes = b"# Done\n\n## Goal\nShip.\n"
    (build_dir / "plan.md").write_bytes(plan_bytes)
    plan_sha = hashlib.sha256(plan_bytes).hexdigest()[:8]
    (build_dir / "runs" / "20261224-1200_dev_a1b2.md").write_text(
        f"Plan-SHA: {plan_sha}\nActor: dev\nResult: pass\nCommit: {head_sha}\n",
        encoding="utf-8",
    )

    ready_dir = repo / "vibe" / "works" / "build" / "2026-12-24-next"
    ready_dir.mkdir(parents=True)
    (ready_dir / "plan.md").write_text("# Next\n\nDepends-On: 2026-12-24-done\n", encoding="utf-8")

    dbg_dir = repo / "vibe" / "works" / "debug" / "2026-12-24-bug"
    dbg_dir.mkdir(parents=True)
    (dbg_dir / "issue.md").write_text("# Bug\n\n## Symptom\nCrash.\n", encoding="utf-8")

    j_code, j_out, _ = _run_vibe(capsys, ["-C", str(repo), "status", "--json"])
    assert j_code == 0
    payload = json.loads(j_out)
    assert payload["schema_version"] == 2
    assert {w["work_id"]: w["status"] for w in payload["works"]} == {
        "2026-12-24-next": "READY",
        "2026-12-24-bug": "OPEN",
    }

    j_all_code, j_all_out, _ = _run_vibe(capsys, ["-C", str(repo), "status", "--all", "--json"])
    assert j_all_code == 0
    all_payload = json.loads(j_all_out)
    assert {w["work_id"]: w["status"] for w in all_payload["works"]}["2026-12-24-done"] == "DONE"

    # Foreign file in vibe/tmp/ fails tmp-guard (exit 1) without deleting the file
    foreign = repo / "vibe" / "tmp" / "notes.md"
    foreign.write_text("keep me\n", encoding="utf-8")
    tmp_code, tmp_out, _ = _run_vibe(capsys, ["-C", str(repo), "check", "--only", "tmp-guard"])
    assert tmp_code == 1
    assert "tmp-foreign-file" in tmp_out
    assert foreign.exists()
    foreign.unlink()

    # DAG violation fails markdown-dag (exit 1)
    terms_path = repo / "vibe" / "TERMS.md"
    orig_terms = terms_path.read_text(encoding="utf-8")
    terms_path.write_text(orig_terms + "\n[bad](RULES.md)\n", encoding="utf-8")
    dag_code, dag_out, _ = _run_vibe(capsys, ["-C", str(repo), "check", "--only", "markdown-dag"])
    assert dag_code == 1
    assert "dag-forbidden-link" in dag_out
    terms_path.write_text(orig_terms, encoding="utf-8")

    # Modifying protected file fails unless --allow-protected is passed
    rules_path = repo / "vibe" / "RULES.md"
    orig_rules = rules_path.read_text(encoding="utf-8")
    rules_path.write_text(orig_rules + "\n# edit\n", encoding="utf-8")
    prot_fail, _, _ = _run_vibe(capsys, ["-C", str(repo), "check", "--only", "protected-files"])
    assert prot_fail == 1
    prot_ok, _, _ = _run_vibe(
        capsys, ["-C", str(repo), "check", "--only", "protected-files", "--allow-protected"]
    )
    assert prot_ok == 0
    rules_path.write_text(orig_rules, encoding="utf-8")

    # Secret leak fails safety check without echoing secret
    secret = "AKIA" + "0123456789ABCDEF"
    (repo / "src" / "leak.py").write_text(f"K = '{secret}'\n", encoding="utf-8")
    sec_code, sec_out, _ = _run_vibe(capsys, ["-C", str(repo), "check", "--only", "safety"])
    assert sec_code == 1
    assert "secret-aws-key" in sec_out
    assert secret not in sec_out
    (repo / "src" / "leak.py").unlink()

    # Unknown --only check returns exit 2
    unk_code, _, unk_err = _run_vibe(capsys, ["-C", str(repo), "check", "--only", "nope"])
    assert unk_code == 2
    assert "[ERR]" in unk_err


def test_v2_local_mode_keeps_git_status_clean(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repo = tmp_path / "ext"
    repo.mkdir()
    _init_git_repo(repo)
    (repo / "README.md").write_text("# External Repo\n", encoding="utf-8")
    _git(repo, "add", "README.md")
    _git(repo, "commit", "-m", "init")

    init_code, _, _ = _run_vibe(capsys, ["-C", str(repo), "init", "--local"])
    assert init_code == 0
    assert not (repo / "AGENTS.md").exists()
    assert (repo / "vibe" / "config.toml").is_file()
    assert (repo / "vibe" / "RULES.md").is_file()
    assert _git(repo, "status", "--porcelain").stdout.strip() == ""

    chk_code, _, _ = _run_vibe(capsys, ["-C", str(repo), "check"])
    assert chk_code == 0

    st_code, st_out, _ = _run_vibe(capsys, ["-C", str(repo), "status"])
    assert st_code == 0
    assert "AGENTS.md absent (local mode)" in st_out
