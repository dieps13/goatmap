"""End-to-end tests for Show Me The Goat v2 launcher (init, status, check)."""

import hashlib
import json
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from baa.cli import build_parser, main
from baa.cli.check_cmd import run_check
from baa.core import ExitCode, list_repo_files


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


def _run_baa(capsys: pytest.CaptureFixture[str], argv: list[str]) -> tuple[int, str, str]:
    code = main(argv)
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_version_and_exact_three_command_surface(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _err = _run_baa(capsys, ["--version"])
    assert code == 0
    assert out.strip() == "baa 0.9.0"

    help_text = build_parser().format_help()
    assert "{init,status,check}" in help_text
    for removed in ("doctor", "map", "memory"):
        assert f" {removed}," not in help_text
        assert f",{removed}" not in help_text

    # Unknown subcommand exits 2
    bad_code, _bad_out, bad_err = _run_baa(capsys, ["doctor"])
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
    dry_code, dry_out, _ = _run_baa(capsys, ["-C", str(repo), "init", "--dry-run"])
    assert dry_code == 0
    assert not (repo / "goat").exists()
    assert not (repo / "AGENTS.md").exists()
    assert "SUMMARY: PASS" in dry_out

    # Full init scaffolds complete v2 Markdown layout without opt-in hooks
    init_code, _init_out, _ = _run_baa(capsys, ["-C", str(repo), "init"])
    assert init_code == 0
    assert (repo / "README.md").is_file()
    assert (repo / "AGENTS.md").is_file()
    assert (repo / "goat" / "config.toml").is_file()
    assert (repo / "goat" / "LAWS.md").is_file()
    assert (repo / "goat" / "TRAIL.md").is_file()
    assert (repo / "goat" / "LEGEND.md").is_file()
    assert (repo / "goat" / "craft" / "_template.md").is_file()
    assert not (repo / "goat" / "craft" / "swarm.md").exists()
    assert (repo / "goat" / "map" / "rfcs" / "open").is_dir()
    assert (repo / "goat" / "tracks" / "build").is_dir()
    assert (repo / "goat" / "camp" / "logs").is_dir()
    assert not (repo / ".githooks" / "pre-commit").exists()
    hooks_proc = subprocess.run(
        ["git", "config", "--get", "core.hooksPath"],
        cwd=repo,
        shell=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert hooks_proc.returncode != 0

    # Initial check (fast and full) and status pass
    chk_fast, _, _ = _run_baa(capsys, ["-C", str(repo), "check", "--fast"])
    assert chk_fast == 0
    chk_full, _, _ = _run_baa(capsys, ["-C", str(repo), "check"])
    assert chk_full == 0
    st_code, st_out, _ = _run_baa(capsys, ["-C", str(repo), "status", "--map"])
    assert st_code == 0
    assert "HEALTH:" in st_out
    assert "[PASS] hooks" in st_out
    assert "REPO:" in st_out
    assert "TRACKS:" in st_out
    assert "src/main.py: start_app" in st_out

    # Commit scaffolded baseline (--no-verify because temp repo has no local .venv)
    _git(repo, "add", ".")
    _git(repo, "commit", "--no-verify", "-m", "chore: init baa v2")
    head_sha = _git(repo, "rev-parse", "--short", "HEAD").stdout.strip()

    # Add build + debug works and inspect derived statuses
    build_dir = repo / "goat" / "tracks" / "build" / "2026-12-24-done"
    (build_dir / "runs").mkdir(parents=True)
    plan_bytes = b"# Done\n\n## Goal\nShip.\n"
    (build_dir / "plan.md").write_bytes(plan_bytes)
    plan_sha = hashlib.sha256(plan_bytes).hexdigest()[:8]
    (build_dir / "runs" / "20261224-1200_dev_a1b2.md").write_text(
        f"Plan-SHA: {plan_sha}\nActor: dev\nResult: pass\nCommit: {head_sha}\n",
        encoding="utf-8",
    )

    ready_dir = repo / "goat" / "tracks" / "build" / "2026-12-24-next"
    ready_dir.mkdir(parents=True)
    (ready_dir / "plan.md").write_text("# Next\n\nDepends-On: 2026-12-24-done\n", encoding="utf-8")

    dbg_dir = repo / "goat" / "tracks" / "debug" / "2026-12-24-bug"
    dbg_dir.mkdir(parents=True)
    (dbg_dir / "issue.md").write_text("# Bug\n\n## Symptom\nCrash.\n", encoding="utf-8")

    j_code, j_out, _ = _run_baa(capsys, ["-C", str(repo), "status", "--json"])
    assert j_code == 0
    payload = json.loads(j_out)
    assert payload["schema_version"] == 2
    assert {w["item_id"]: w["status"] for w in payload["tracks"]} == {
        "2026-12-24-next": "READY",
        "2026-12-24-bug": "OPEN",
    }

    j_all_code, j_all_out, _ = _run_baa(capsys, ["-C", str(repo), "status", "--all", "--json"])
    assert j_all_code == 0
    all_payload = json.loads(j_all_out)
    assert {w["item_id"]: w["status"] for w in all_payload["tracks"]}["2026-12-24-done"] == "DONE"

    # Foreign file in goat/camp/ fails camp-guard (exit 1) without deleting the file
    foreign = repo / "goat" / "camp" / "notes.md"
    foreign.write_text("keep me\n", encoding="utf-8")
    tmp_code, tmp_out, _ = _run_baa(capsys, ["-C", str(repo), "check", "--only", "camp-guard"])
    assert tmp_code == 1
    assert "camp-foreign-file" in tmp_out
    assert foreign.exists()
    foreign.unlink()

    # DAG violation fails markdown-dag (exit 1)
    terms_path = repo / "goat" / "LEGEND.md"
    orig_terms = terms_path.read_text(encoding="utf-8")
    terms_path.write_text(orig_terms + "\n[bad](LAWS.md)\n", encoding="utf-8")
    dag_code, dag_out, _ = _run_baa(capsys, ["-C", str(repo), "check", "--only", "markdown-dag"])
    assert dag_code == 1
    assert "dag-forbidden-link" in dag_out
    terms_path.write_text(orig_terms, encoding="utf-8")

    # Modifying protected file fails unless --allow-protected is passed
    rules_path = repo / "goat" / "LAWS.md"
    orig_rules = rules_path.read_text(encoding="utf-8")
    rules_path.write_text(orig_rules + "\n# edit\n", encoding="utf-8")
    prot_fail, _, _ = _run_baa(capsys, ["-C", str(repo), "check", "--only", "protected-files"])
    assert prot_fail == 1
    prot_ok, _, _ = _run_baa(
        capsys, ["-C", str(repo), "check", "--only", "protected-files", "--allow-protected"]
    )
    assert prot_ok == 0
    rules_path.write_text(orig_rules, encoding="utf-8")

    # Secret leak fails safety check without echoing secret
    secret = "AKIA" + "0123456789ABCDEF"
    (repo / "src" / "leak.py").write_text(f"K = '{secret}'\n", encoding="utf-8")
    sec_code, sec_out, _ = _run_baa(capsys, ["-C", str(repo), "check", "--only", "safety"])
    assert sec_code == 1
    assert "secret-aws-key" in sec_out
    assert secret not in sec_out
    (repo / "src" / "leak.py").unlink()

    # Unknown --only check returns exit 2
    unk_code, _, unk_err = _run_baa(capsys, ["-C", str(repo), "check", "--only", "nope"])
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

    init_code, _, _ = _run_baa(capsys, ["-C", str(repo), "init", "--local"])
    assert init_code == 0
    assert not (repo / "AGENTS.md").exists()
    assert (repo / "goat" / "config.toml").is_file()
    assert (repo / "goat" / "LAWS.md").is_file()
    assert (repo / "goat" / "TRAIL.md").is_file()
    assert (repo / "goat" / "LEGEND.md").is_file()
    assert _git(repo, "status", "--porcelain").stdout.strip() == ""

    chk_code, _, _ = _run_baa(capsys, ["-C", str(repo), "check"])
    assert chk_code == 0

    st_code, st_out, _ = _run_baa(capsys, ["-C", str(repo), "status"])
    assert st_code == 0
    assert "AGENTS.md absent (local mode)" in st_out


def test_v3_lab_profile_cruise_workflow(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repo = tmp_path / "labrepo"
    repo.mkdir()
    _init_git_repo(repo)
    (repo / "src").mkdir()
    (repo / "src" / "model.py").write_text("def run_exp() -> None:\n    pass\n", encoding="utf-8")

    init_code, _, _ = _run_baa(
        capsys, ["-C", str(repo), "init", "--with", "briefs,literature", "--mode", "cruise"]
    )
    assert init_code == 0
    assert (repo / "literature" / "sources.bib").is_file()
    assert (repo / "literature" / "archive").is_dir()
    assert (repo / "goat" / "craft" / "_template.md").is_file()
    assert not (repo / "goat" / "craft" / "swarm.md").exists()
    assert (repo / "goat" / "map" / "briefs" / "_template.md").is_file()
    assert (repo / "literature" / "findings" / "_template.md").is_file()
    assert not (repo / "literature" / "surveys").exists()
    assert (repo / "goat" / "tracks" / "debug").is_dir()
    assert (repo / "goat" / "tracks" / "survey").is_dir()
    assert (repo / "goat" / "tracks" / "lab").is_dir()
    assert (repo / "goat" / "tracks" / "deliver").is_dir()

    chk_code, _, _ = _run_baa(capsys, ["-C", str(repo), "check"])
    assert chk_code == 0

    st_code, st_out, _ = _run_baa(capsys, ["-C", str(repo), "status"])
    assert st_code == 0
    assert "capabilities=briefs,literature" in st_out
    assert "profile=" not in st_out

    # Commit scaffolded baseline before testing gitignored PDFs and lab works
    _git(repo, "add", ".")
    _git(repo, "commit", "--no-verify", "-m", "chore: init baa lab")
    head_sha = _git(repo, "rev-parse", "--short", "HEAD").stdout.strip()

    # Ignored PDF under literature/archive/ is skipped by git, safety, and markdown-dag
    sample_pdf = repo / "literature" / "archive" / "sample.pdf"
    fake_secret = "AKIA" + "0123456789ABCDEF"
    sample_pdf.write_bytes(f"%PDF-1.4\n{fake_secret}\n[bad](missing.md)\n".encode("ascii"))
    assert _git(repo, "status", "--porcelain").stdout.strip() == ""
    sec_code, _, _ = _run_baa(capsys, ["-C", str(repo), "check", "--only", "safety"])
    assert sec_code == 0
    dag_code, _, _ = _run_baa(capsys, ["-C", str(repo), "check", "--only", "markdown-dag"])
    assert dag_code == 0

    # Add lab works with confirmed / disproved / inconclusive outcomes + survey work
    for slug, outcome in (
        ("2026-12-24-h1", "confirmed"),
        ("2026-12-24-h2", "disproved"),
        ("2026-12-24-h3", "inconclusive"),
    ):
        work_dir = repo / "goat" / "tracks" / "lab" / slug
        (work_dir / "runs").mkdir(parents=True)
        plan_bytes = f"# {slug}\n\n## Hypothesis\nTest {outcome}.\n".encode("ascii")
        (work_dir / "plan.md").write_bytes(plan_bytes)
        plan_sha = hashlib.sha256(plan_bytes).hexdigest()[:8]
        (work_dir / "runs" / "20261224-1200_dev_a1b2.md").write_text(
            f"Plan-SHA: {plan_sha}\nActor: dev\nOutcome: {outcome}\nCommit: {head_sha}\n",
            encoding="utf-8",
        )

    survey_dir = repo / "goat" / "tracks" / "survey" / "2026-12-24-lit"
    (survey_dir / "steps").mkdir(parents=True)
    (survey_dir / "topic.md").write_text("# Survey\n\nCollect baselines.\n", encoding="utf-8")
    (survey_dir / "steps" / "20261224-1200_dev_b2c3.md").write_text(
        "Type: search\nActor: dev\n", encoding="utf-8"
    )

    j_code, j_out, _ = _run_baa(capsys, ["-C", str(repo), "status", "--all", "--json"])
    assert j_code == 0
    payload = json.loads(j_out)
    assert payload["repo"]["capabilities"] == ["briefs", "literature"]
    assert "profile" not in payload["repo"]
    assert "mode" not in payload["repo"]
    assert "reviewer" not in payload["repo"]
    by_id = {w["item_id"]: w for w in payload["tracks"]}
    assert by_id["2026-12-24-h1"]["status"] == "DONE"
    assert "outcome=confirmed" in by_id["2026-12-24-h1"]["detail"]
    assert by_id["2026-12-24-h2"]["status"] == "DONE"
    assert "outcome=disproved" in by_id["2026-12-24-h2"]["detail"]
    assert by_id["2026-12-24-h3"]["status"] == "IN_PROGRESS"
    assert "outcome=inconclusive" in by_id["2026-12-24-h3"]["detail"]
    assert by_id["2026-12-24-lit"]["track"] == "survey"
    assert by_id["2026-12-24-lit"]["status"] == "INVESTIGATING"


def test_v3_strict_mode_protects_process_md(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repo = tmp_path / "strictrepo"
    repo.mkdir()
    _init_git_repo(repo)

    init_code, _, _ = _run_baa(capsys, ["-C", str(repo), "init", "--mode", "strict"])
    assert init_code == 0
    st_code, st_out, _ = _run_baa(capsys, ["-C", str(repo), "status"])
    assert st_code == 0
    assert "capabilities=specs" in st_out

    _git(repo, "add", ".")
    _git(repo, "commit", "--no-verify", "-m", "chore: init baa strict")

    process_path = repo / "goat" / "TRAIL.md"
    process_path.write_text(
        process_path.read_text(encoding="utf-8") + "\n# unauthorized edit\n",
        encoding="utf-8",
    )
    prot_fail, _, _ = _run_baa(capsys, ["-C", str(repo), "check", "--only", "protected-files"])
    assert prot_fail == 1
    prot_ok, _, _ = _run_baa(
        capsys, ["-C", str(repo), "check", "--only", "protected-files", "--allow-protected"]
    )
    assert prot_ok == 0


def test_init_keeps_tracks_build_tracked_when_root_ignores_build(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repo = tmp_path / "pyrepo"
    repo.mkdir()
    _init_git_repo(repo)
    (repo / ".gitignore").write_text("build/\n", encoding="utf-8")

    init_code, _, _ = _run_baa(capsys, ["-C", str(repo), "init"])
    assert init_code == 0

    plan_rel = "goat/tracks/build/2026-12-25-demo/plan.md"
    plan_path = repo / plan_rel
    plan_path.parent.mkdir(parents=True, exist_ok=True)
    plan_path.write_text("# Demo\n\n## Goal\nKeep tracked.\n", encoding="utf-8")

    ignored_proc = subprocess.run(
        ["git", "check-ignore", plan_rel],
        cwd=repo,
        shell=False,
        capture_output=True,
        text=True,
        check=False,
    )
    assert ignored_proc.returncode != 0
    assert plan_rel in list_repo_files(repo)


def test_status_reports_both_track_error_and_track_stale(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repo = tmp_path / "mixedtracks"
    repo.mkdir()
    _init_git_repo(repo)

    init_code, _, _ = _run_baa(capsys, ["-C", str(repo), "init"])
    assert init_code == 0

    err_dir = repo / "goat" / "tracks" / "build" / "2026-12-25-missing-plan"
    err_dir.mkdir(parents=True, exist_ok=True)

    stale_dir = repo / "goat" / "tracks" / "build" / "2026-12-25-stale"
    (stale_dir / "runs").mkdir(parents=True, exist_ok=True)
    (stale_dir / "plan.md").write_text("# Stale\n\n## Goal\nChanged.\n", encoding="utf-8")
    (stale_dir / "runs" / "2026-12-25_agent.md").write_text(
        "Plan-SHA: 00000000\nActor: agent\nResult: pass\nCommit: -\n",
        encoding="utf-8",
    )

    code, out, _ = _run_baa(capsys, ["-C", str(repo), "status", "--json"])
    assert code == 2
    payload = json.loads(out)
    tracks_health = next(item for item in payload["health"] if item["id"] == "tracks")
    assert tracks_health["status"] == "error"
    rules = {finding["rule"] for finding in tracks_health["findings"]}
    assert {"track-error", "track-stale"}.issubset(rules)


def test_branch_guard_opt_in_and_tag_activation(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repo = tmp_path / "taggedrepo"
    repo.mkdir()
    _init_git_repo(repo)
    _git(repo, "checkout", "-B", "main")

    init_code, _, _ = _run_baa(
        capsys,
        ["-C", str(repo), "init", "--protect-main", "--protect-after-tag", "v*"],
    )
    assert init_code == 0

    _git(repo, "add", ".")
    _git(repo, "commit", "--no-verify", "-m", "chore: init guarded repo")

    dirty_file = repo / "scratch.txt"
    dirty_file.write_text("pending change\n", encoding="utf-8")

    before_code, _, _ = _run_baa(
        capsys,
        ["-C", str(repo), "check", "--only", "branch-guard"],
    )
    assert before_code == 0

    _git(repo, "tag", "v0.1.0")
    after_code, _, _ = _run_baa(
        capsys,
        ["-C", str(repo), "check", "--only", "branch-guard"],
    )
    assert after_code == 1

    override_code, _, _ = _run_baa(
        capsys,
        ["-C", str(repo), "check", "--only", "branch-guard", "--allow-main"],
    )
    assert override_code == 0

    dirty_file.unlink()
    clean_after_code, _, _ = _run_baa(
        capsys,
        ["-C", str(repo), "check", "--only", "branch-guard"],
    )
    assert clean_after_code == 0


def test_init_preserves_custom_fenced_agents_without_force(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repo = tmp_path / "agentsrepo"
    repo.mkdir()
    _init_git_repo(repo)

    assert _run_baa(capsys, ["-C", str(repo), "init"])[0] == 0
    agents_path = repo / "AGENTS.md"
    customized = (
        "<!-- goat:start -->\n# Custom Map\n\nCustom verification note.\n<!-- goat:end -->\n"
    )
    agents_path.write_text(customized, encoding="utf-8", newline="\n")

    # Re-running baa init without --force preserves customized fenced AGENTS.md.
    skip_code, skip_out, _ = _run_baa(capsys, ["-C", str(repo), "init"])
    assert skip_code == 0
    assert "init-skipped-existing" in skip_out
    assert agents_path.read_text(encoding="utf-8") == customized

    # --force overwrites the managed fenced block.
    force_code, _, _ = _run_baa(capsys, ["-C", str(repo), "init", "--force"])
    assert force_code == 0
    forced_text = agents_path.read_text(encoding="utf-8")
    assert "Custom verification note." not in forced_text
    assert "<!-- goat:start -->" in forced_text

    # Existing AGENTS.md without fence markers gets the managed fence appended.
    agents_path.write_text("# Existing Guide\n\nKeep me.\n", encoding="utf-8", newline="\n")
    append_code, _, _ = _run_baa(capsys, ["-C", str(repo), "init"])
    assert append_code == 0
    appended_text = agents_path.read_text(encoding="utf-8")
    assert "# Existing Guide" in appended_text
    assert "<!-- goat:start -->" in appended_text

    # Damaged fence markers still fail with exit 2 even with --force.
    agents_path.write_text("<!-- goat:start -->\n# Broken\n", encoding="utf-8", newline="\n")
    err_code, _, err_out = _run_baa(capsys, ["-C", str(repo), "init", "--force"])
    assert err_code == 2
    assert "[ERR]" in err_out


def test_all_capabilities_with_none_and_oversized_agents_warning(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    full_repo = tmp_path / "fullrepo"
    full_repo.mkdir()
    _init_git_repo(full_repo)
    (full_repo / "AGENTS.md").write_text("# Legacy\n" + "line\n" * 60, encoding="utf-8")

    code, out, _ = _run_baa(
        capsys, ["-C", str(full_repo), "init", "--with", "specs,briefs,literature"]
    )
    assert code == 0
    assert "agents-budget-exceeded" in out
    assert (full_repo / "goat" / "map" / "specs" / "features" / "_template.md").is_file()
    assert (full_repo / "goat" / "map" / "briefs" / "_template.md").is_file()
    assert (full_repo / "literature" / "sources.bib").is_file()
    assert not (full_repo / "literature" / "surveys").exists()
    assert (full_repo / "goat" / "tracks" / "debug").is_dir()

    st_code, st_out, _ = _run_baa(capsys, ["-C", str(full_repo), "status", "--json"])
    assert st_code == 0
    payload = json.loads(st_out)
    assert payload["repo"]["capabilities"] == ["specs", "briefs", "literature"]

    none_repo = tmp_path / "nonerepo"
    none_repo.mkdir()
    _init_git_repo(none_repo)
    n_code, _, _ = _run_baa(capsys, ["-C", str(none_repo), "init", "--with", "none"])
    assert n_code == 0
    assert not (none_repo / "goat" / "map" / "specs").exists()
    assert not (none_repo / "goat" / "map" / "briefs").exists()
    assert not (none_repo / "literature").exists()
    assert (none_repo / "goat" / "tracks" / "debug").is_dir()
    assert _run_baa(capsys, ["-C", str(none_repo), "check"])[0] == 0
    st_none_code, st_none_out, _ = _run_baa(capsys, ["-C", str(none_repo), "status"])
    assert st_none_code == 0
    assert "capabilities=none" in st_none_out

    for bad_args in (
        ["-C", str(none_repo), "init", "--with", "bogus"],
        ["-C", str(none_repo), "init", "--with", "none,specs"],
        ["-C", str(none_repo), "init", "--profile", "lab"],
        ["-C", str(none_repo), "init", "--hooks"],
    ):
        bad_code, _, _ = _run_baa(capsys, bad_args)
        assert bad_code == 2


def test_status_detects_manual_pre_commit_hook(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repo = tmp_path / "hooksrepo"
    repo.mkdir()
    _init_git_repo(repo)

    code, _, _ = _run_baa(capsys, ["-C", str(repo), "init"])
    assert code == 0
    assert not (repo / ".githooks" / "pre-commit").exists()

    hook = repo / ".githooks" / "pre-commit"
    hook.parent.mkdir(parents=True, exist_ok=True)
    hook.write_text("#!/usr/bin/env sh\nexit 0\n", encoding="utf-8")

    # When pre-commit exists without core.hooksPath, status emits hooks-not-configured.
    st2_code, st2_out, _ = _run_baa(capsys, ["-C", str(repo), "status", "--json"])
    assert st2_code == 0
    hooks_skip = next(
        item for item in json.loads(st2_out)["health"] if item["id"] == "hooks"
    )
    assert hooks_skip["status"] == "skip"
    assert hooks_skip["findings"][0]["rule"] == "hooks-not-configured"

    _git(repo, "config", "core.hooksPath", ".githooks")
    st_code, st_out, _ = _run_baa(capsys, ["-C", str(repo), "status", "--json"])
    assert st_code == 0
    hooks_entry = next(
        item for item in json.loads(st_out)["health"] if item["id"] == "hooks"
    )
    assert hooks_entry["status"] == "pass"

    # Removing .githooks/pre-commit keeps hooks passing.
    hook.unlink()
    st3_code, st3_out, _ = _run_baa(capsys, ["-C", str(repo), "status", "--json"])
    assert st3_code == 0
    hooks_pass = next(
        item for item in json.loads(st3_out)["health"] if item["id"] == "hooks"
    )
    assert hooks_pass["status"] == "pass"


def test_check_record_writes_verified_run_and_enforces_full_clean_rules(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repo = tmp_path / "recordrepo"
    repo.mkdir()
    _init_git_repo(repo)
    assert _run_baa(capsys, ["-C", str(repo), "init"])[0] == 0

    build_dir = repo / "goat" / "tracks" / "build" / "2026-12-29-demo"
    build_dir.mkdir(parents=True)
    plan_bytes = b"# Demo\n\n## Scope\nVerify check --record.\n"
    (build_dir / "plan.md").write_bytes(plan_bytes)
    plan_sha = hashlib.sha256(plan_bytes).hexdigest()[:8]

    # Dirty tree: pass receipt records Commit: - and keeps track IN_PROGRESS.
    dirty_code, dirty_out, _ = _run_baa(
        capsys,
        ["-C", str(repo), "check", "--record", "build/2026-12-29-demo", "--json"],
    )
    assert dirty_code == 0
    dirty_payload = json.loads(dirty_out)
    rec_check = next(c for c in dirty_payload["checks"] if c["id"] == "record")
    assert rec_check["findings"][0]["rule"] == "run-recorded"
    dirty_run = repo / rec_check["findings"][0]["path"]
    assert dirty_run.is_file()
    dirty_text = dirty_run.read_text(encoding="utf-8")
    assert f"- **Plan-SHA:** {plan_sha}" in dirty_text
    assert "- **Result:** pass" in dirty_text
    assert "- **Commit:** -" in dirty_text
    assert "- **Recorded-By:** `baa check --record`" in dirty_text
    st_code, st_out, _ = _run_baa(capsys, ["-C", str(repo), "status", "--json"])
    assert st_code == 0
    item = next(t for t in json.loads(st_out)["tracks"] if t["item_id"] == "2026-12-29-demo")
    assert item["status"] == "IN_PROGRESS"

    # Clean committed tree: pass receipt records HEAD[:7] and closes track as DONE.
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "feat: add demo plan and dirty receipt")
    head7 = _git(repo, "rev-parse", "--short=7", "HEAD").stdout.strip()
    clean_code, clean_out, _ = _run_baa(
        capsys,
        [
            "-C",
            str(repo),
            "check",
            "--record",
            "build/2026-12-29-demo",
            "--actor",
            "ci",
            "--json",
        ],
    )
    assert clean_code == 0
    clean_rec = next(c for c in json.loads(clean_out)["checks"] if c["id"] == "record")
    clean_run = repo / clean_rec["findings"][0]["path"]
    assert clean_run != dirty_run
    assert clean_run.name.endswith("_ci.md")
    clean_text = clean_run.read_text(encoding="utf-8")
    assert f"- **Commit:** {head7}" in clean_text
    assert "- **Actor:** ci" in clean_text
    st_all_code, st_all_out, _ = _run_baa(
        capsys, ["-C", str(repo), "status", "--all", "--json"]
    )
    assert st_all_code == 0
    done_item = next(
        t for t in json.loads(st_all_out)["tracks"] if t["item_id"] == "2026-12-29-demo"
    )
    assert done_item["status"] == "DONE"

    # Failing check writes Result: fail and Commit: - while preserving exit 1.
    foreign = repo / "goat" / "camp" / "stray.md"
    foreign.write_text("stray\n", encoding="utf-8")
    fail_code, fail_out, _ = _run_baa(
        capsys,
        ["-C", str(repo), "check", "--record", "build/2026-12-29-demo", "--json"],
    )
    assert fail_code == 1
    fail_rec = next(c for c in json.loads(fail_out)["checks"] if c["id"] == "record")
    fail_text = (repo / fail_rec["findings"][0]["path"]).read_text(encoding="utf-8")
    assert "- **Result:** fail" in fail_text
    assert "- **Commit:** -" in fail_text
    foreign.unlink()

    # Invalid invocations return exit 2.
    for bad_args in (
        ["-C", str(repo), "check", "--fast", "--record", "build/2026-12-29-demo"],
        ["-C", str(repo), "check", "--only", "safety", "--record", "build/2026-12-29-demo"],
        ["-C", str(repo), "check", "--record", "build/missing"],
        ["-C", str(repo), "check", "--record", "debug/2026-12-29-bug"],
        ["-C", str(repo), "check", "--record", "build/2026-12-29-demo", "--actor", "bad actor"],
    ):
        bad_code, _, bad_err = _run_baa(capsys, bad_args)
        assert bad_code == 2
        assert "[ERR]" in bad_err


def test_check_base_goat_actor_concurrent_record_and_status_worktrees(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = tmp_path / "teamrepo"
    repo.mkdir()
    _init_git_repo(repo)
    _git(repo, "checkout", "-B", "main")
    assert _run_baa(capsys, ["-C", str(repo), "init"])[0] == 0
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "chore: baseline")

    # Feature branch commits a protected file edit -> fails only with --base main.
    _git(repo, "checkout", "-b", "feat/laws-change")
    laws = repo / "goat" / "LAWS.md"
    laws.write_text(laws.read_text(encoding="utf-8") + "\n# change\n", encoding="utf-8")
    _git(repo, "add", "goat/LAWS.md")
    _git(repo, "commit", "-m", "docs: edit laws")

    assert _run_baa(capsys, ["-C", str(repo), "check", "--only", "protected-files"])[0] == 0
    base_fail, base_out, _ = _run_baa(
        capsys, ["-C", str(repo), "check", "--only", "protected-files", "--base", "main"]
    )
    assert base_fail == 1
    assert "goat/LAWS.md" in base_out
    assert (
        _run_baa(
            capsys,
            [
                "-C",
                str(repo),
                "check",
                "--only",
                "protected-files",
                "--base",
                "main",
                "--allow-protected",
            ],
        )[0]
        == 0
    )
    assert (
        _run_baa(capsys, ["-C", str(repo), "check", "--base", "nonexistent-ref-xyz"])[0] == 2
    )

    # GOAT_BASE_REF environment fallback matches --base behavior.
    monkeypatch.setenv("GOAT_BASE_REF", "main")
    env_fail, env_out, _ = _run_baa(
        capsys, ["-C", str(repo), "check", "--only", "protected-files"]
    )
    assert env_fail == 1
    assert "goat/LAWS.md" in env_out
    monkeypatch.setenv("GOAT_BASE_REF", "nonexistent-ref-xyz")
    assert _run_baa(capsys, ["-C", str(repo), "check"])[0] == 2
    monkeypatch.delenv("GOAT_BASE_REF")

    # GOAT_ACTOR default and invalid validation.
    build_dir = repo / "goat" / "tracks" / "build" / "2026-12-30-race"
    build_dir.mkdir(parents=True)
    (build_dir / "plan.md").write_text("# Race\n\nOwns: src/alpha/\n", encoding="utf-8")
    monkeypatch.setenv("GOAT_ACTOR", "agent-alpha")
    rec_code, rec_out, _ = _run_baa(
        capsys,
        ["-C", str(repo), "check", "--record", "build/2026-12-30-race", "--json"],
    )
    assert rec_code == 0
    rec_entry = next(c for c in json.loads(rec_out)["checks"] if c["id"] == "record")
    rec_path = repo / rec_entry["findings"][0]["path"]
    assert rec_path.name.endswith("_agent-alpha.md")
    assert "- **Actor:** agent-alpha" in rec_path.read_text(encoding="utf-8")

    monkeypatch.setenv("GOAT_ACTOR", "bad actor")
    bad_actor_code, _, bad_actor_err = _run_baa(
        capsys,
        ["-C", str(repo), "check", "--record", "build/2026-12-30-race"],
    )
    assert bad_actor_code == 2
    assert "[ERR]" in bad_actor_err
    monkeypatch.delenv("GOAT_ACTOR")

    # Concurrent --record calls create unique receipt files with zero overwrites.
    def record_once(_idx: int) -> str:
        code, results = run_check(
            repo,
            record="build/2026-12-30-race",
            actor="bot",
        )
        assert code == ExitCode.PASS
        rec = next(item for item in results if item.id == "record")
        assert rec.findings[0].path is not None
        return rec.findings[0].path

    with ThreadPoolExecutor(max_workers=6) as pool:
        created_paths = list(pool.map(record_once, range(6)))
    assert len(set(created_paths)) == 6
    assert all((repo / rel).is_file() for rel in created_paths)

    # Linked worktree appears in baa status text and JSON.
    wt_dir = tmp_path / "teamrepo-wt"
    _git(repo, "worktree", "add", "-b", "feat/wt", str(wt_dir), "main")
    st_code, st_out, _ = _run_baa(capsys, ["-C", str(repo), "status"])
    assert st_code == 0
    assert "worktrees:" in st_out
    assert "feat/wt ->" in st_out
    assert "[owns: src/alpha]" in st_out

    st_j_code, st_j_out, _ = _run_baa(capsys, ["-C", str(repo), "status", "--json"])
    assert st_j_code == 0
    st_payload = json.loads(st_j_out)
    assert len(st_payload["repo"]["worktrees"]) == 2

    # Overlapping Owns fails baa status with exit 1.
    overlap_dir = repo / "goat" / "tracks" / "build" / "2026-12-30-overlap"
    overlap_dir.mkdir(parents=True)
    (overlap_dir / "plan.md").write_text(
        "# Overlap\n\nOwns: src/alpha/core.py\n", encoding="utf-8"
    )
    ov_code, ov_out, _ = _run_baa(capsys, ["-C", str(repo), "status", "--json"])
    assert ov_code == 1
    tracks_res = next(h for h in json.loads(ov_out)["health"] if h["id"] == "tracks")
    assert any(f["rule"] == "track-ownership-overlap" for f in tracks_res["findings"])


def test_record_receipt_microsecond_and_zero_padded_ordering(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import re
    from datetime import UTC, datetime

    import baa.cli.check_cmd as check_cmd_mod

    repo = tmp_path / "orderrepo"
    repo.mkdir()
    _init_git_repo(repo)
    assert _run_baa(capsys, ["-C", str(repo), "init"])[0] == 0
    runs_dir = repo / "goat" / "tracks" / "build" / "ord" / "runs"
    runs_dir.mkdir(parents=True)
    (repo / "goat" / "tracks" / "build" / "ord" / "plan.md").write_text(
        "# Ord\n", encoding="utf-8"
    )

    t1 = datetime(2026, 12, 30, 9, 31, 37, 100000, tzinfo=UTC)
    t2 = datetime(2026, 12, 30, 9, 31, 37, 900000, tzinfo=UTC)

    class _FakeDatetime:
        current: datetime = t1

        @classmethod
        def now(cls, tz: object = None) -> datetime:
            del tz
            return cls.current

    monkeypatch.setattr(check_cmd_mod, "datetime", _FakeDatetime)
    _code1, res1 = run_check(repo, record="build/ord", actor="bob")
    _FakeDatetime.current = t2
    _code2, res2 = run_check(repo, record="build/ord", actor="alice")
    first_rel = next(item for item in res1 if item.id == "record").findings[0].path
    second_rel = next(item for item in res2 if item.id == "record").findings[0].path
    assert first_rel is not None and second_rel is not None
    assert re.search(r"2026-12-30_093137_100000_bob\.md$", first_rel) is not None
    assert re.search(r"2026-12-30_093137_900000_alice\.md$", second_rel) is not None
    assert sorted(p.name for p in runs_dir.glob("*.md"))[-1] == Path(second_rel).name

    # Same microsecond collision uses zero-padded suffixes so _0010 sorts after _0009.
    _FakeDatetime.current = t1
    bot_names: list[str] = []
    for _ in range(11):
        _c, res = run_check(repo, record="build/ord", actor="bot")
        rel = next(item for item in res if item.id == "record").findings[0].path
        assert rel is not None
        bot_names.append(Path(rel).name)
    assert bot_names[0].endswith("_bot.md")
    assert bot_names[1].endswith("_bot_0001.md")
    assert bot_names[10].endswith("_bot_0010.md")
    assert sorted(bot_names)[-1] == bot_names[10]


def test_status_require_owns_and_record_git_username_actor_fallback(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = tmp_path / "autorepo"
    repo.mkdir()
    _init_git_repo(repo)
    _git(repo, "checkout", "-B", "main")
    assert _run_baa(capsys, ["-C", str(repo), "init"])[0] == 0
    cfg_path = repo / "goat" / "config.toml"
    cfg_path.write_text(
        cfg_path.read_text(encoding="utf-8") + "\n[tracks]\nrequire_owns = true\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "chore: baseline init")

    plan_path = repo / "goat" / "tracks" / "build" / "2026-12-31-auto" / "plan.md"
    plan_path.parent.mkdir(parents=True)
    plan_path.write_text("# Auto\n", encoding="utf-8")
    st_fail, st_out, _ = _run_baa(capsys, ["-C", str(repo), "status", "--json"])
    assert st_fail == 1
    tracks_health = next(h for h in json.loads(st_out)["health"] if h["id"] == "tracks")
    assert any(f["rule"] == "track-missing-owns" for f in tracks_health["findings"])

    plan_path.write_text("# Auto\n\nOwns: src/auto/\n", encoding="utf-8")
    assert _run_baa(capsys, ["-C", str(repo), "status"])[0] == 0

    monkeypatch.delenv("GOAT_ACTOR", raising=False)
    for git_name, expected_actor in (
        ("\u0110i\u1ec7p Q.", "diep-q"),
        ("\u4e2d\u6587", "agent"),
    ):
        _git(repo, "config", "user.name", git_name)
        code, out, _ = _run_baa(
            capsys,
            ["-C", str(repo), "check", "--record", "build/2026-12-31-auto", "--json"],
        )
        assert code == 0
        rec = next(c for c in json.loads(out)["checks"] if c["id"] == "record")
        rec_path = repo / rec["findings"][0]["path"]
        assert rec_path.name.endswith(f"_{expected_actor}.md")
        assert f"- **Actor:** {expected_actor}" in rec_path.read_text(encoding="utf-8")

    # Both --fast and --base enforce track-owns-violation when require_owns = true.
    leak_file = repo / "other" / "leak.py"
    leak_file.parent.mkdir(parents=True)
    leak_file.write_text("x = 1\n", encoding="utf-8")
    fast_code, fast_out, _ = _run_baa(
        capsys, ["-C", str(repo), "check", "--fast", "--json"]
    )
    assert fast_code == 1
    fast_th = next(c for c in json.loads(fast_out)["checks"] if c["id"] == "tracks-health")
    assert any(f["rule"] == "track-owns-violation" for f in fast_th["findings"])

    _git(repo, "switch", "-c", "feat/leak")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "feat: out of scope edit")
    base_code, base_out, _ = _run_baa(
        capsys, ["-C", str(repo), "check", "--fast", "--base", "main", "--json"]
    )
    assert base_code == 1
    base_th = next(c for c in json.loads(base_out)["checks"] if c["id"] == "tracks-health")
    assert any(
        f["rule"] == "track-owns-violation" and f["path"] == "other/leak.py"
        for f in base_th["findings"]
    )

    # Linked worktrees report current, locked, and prunable flags in status output.
    wt_dir = tmp_path / "wt-auto"
    _git(repo, "worktree", "add", "-b", "feat/wt-auto", str(wt_dir), "main")
    _git(repo, "worktree", "lock", str(wt_dir))
    st_wt_code, st_wt_out, _ = _run_baa(capsys, ["-C", str(repo), "status"])
    assert st_wt_code == 0
    assert "[current]" in st_wt_out
    assert "[locked]" in st_wt_out
    _git(repo, "worktree", "unlock", str(wt_dir))
    shutil.rmtree(wt_dir)
    _st_pr_code, st_pr_out, _ = _run_baa(capsys, ["-C", str(repo), "status", "--json"])
    wt_entries = json.loads(st_pr_out)["repo"]["worktrees"]
    assert any(entry["prunable"] is True for entry in wt_entries)
