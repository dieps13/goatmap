"""Unit tests for control-plane hardening: branch-guard, tracks-health, and work_item_guard."""

import hashlib
import os
import subprocess
import sys
from pathlib import Path

import pytest

from baa.cli import main as baa_main
from baa.cli.init_cmd import run_init
from baa.core import (
    CORE_CHECK_IDS,
    BaaConfig,
    BudgetsConfig,
    CampConfig,
    CommandsConfig,
    ConfigError,
    DagConfig,
    GitConfig,
    GitError,
    ProtectedConfig,
    TracksConfig,
    list_matching_tags,
    load_config,
)
from baa.gates import run_branch_guard, run_tracks_health

REPO_ROOT = Path(__file__).resolve().parents[2]
PACK_WORK_ITEM_GUARD = REPO_ROOT / "packs" / "checks" / "work_item_guard.py"
GEAR_WORK_ITEM_GUARD = REPO_ROOT / "goat" / "gear" / "04_work_item_guard.py"


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=repo,
        shell=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )


def _init_repo(repo: Path, *, branch: str = "main") -> str:
    repo.mkdir(parents=True, exist_ok=True)
    _git(repo, "init", "-b", branch)
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test User")
    (repo / "README.md").write_text("# Demo\n", encoding="utf-8")
    _git(repo, "add", "README.md")
    _git(repo, "commit", "--no-verify", "-m", "chore: initial commit")
    return _git(repo, "rev-parse", "HEAD").stdout.strip()


def _make_config(
    *,
    protect_branches: tuple[str, ...] = (),
    protect_after_tag: str = "",
) -> BaaConfig:
    return BaaConfig(
        version=2,
        budgets=BudgetsConfig(),
        dag=DagConfig(),
        protected=ProtectedConfig(),
        camp=CampConfig(),
        commands=CommandsConfig(),
        git=GitConfig(
            protect_branches=protect_branches,
            protect_after_tag=protect_after_tag,
        ),
    )


def test_core_check_ids_include_hardening_gates() -> None:
    assert len(CORE_CHECK_IDS) == 7
    assert "tracks-health" in CORE_CHECK_IDS
    assert "branch-guard" in CORE_CHECK_IDS


def test_branch_guard_default_opt_in_and_enforcement(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = tmp_path / "repo"
    _init_repo(repo, branch="main")

    # Default omitted [git] leaves main unblocked even when dirty.
    assert run_branch_guard(repo, _make_config()).status == "pass"

    guarded = _make_config(protect_branches=("main", "master"))
    # Clean main checkout passes (e.g. CI or fresh clone).
    assert run_branch_guard(repo, guarded).status == "pass"

    # Dirty main fails.
    (repo / "scratch.txt").write_text("pending change\n", encoding="utf-8")
    fail_result = run_branch_guard(repo, guarded)
    assert fail_result.status == "fail"
    assert fail_result.findings[0].rule == "protected-branch"

    assert run_branch_guard(repo, guarded, allow_main=True).status == "pass"

    # Environment variable override through CLI exits 0.
    run_init(repo, protect_main=True)
    monkeypatch.setenv("GOAT_ALLOW_MAIN", "1")
    assert baa_main(["-C", str(repo), "check", "--only", "branch-guard"]) == 0
    monkeypatch.delenv("GOAT_ALLOW_MAIN")
    assert baa_main(["-C", str(repo), "check", "--only", "branch-guard"]) == 1

    # Feature branch passes even when dirty.
    _git(repo, "switch", "-c", "feat/demo")
    assert run_branch_guard(repo, guarded).status == "pass"


def test_branch_guard_tag_activation_and_validation(tmp_path: Path) -> None:
    repo = tmp_path / "tagged"
    _init_repo(repo, branch="main")
    cfg = _make_config(protect_branches=("main", "master"), protect_after_tag="v*")

    dirty_file = repo / "scratch.txt"
    dirty_file.write_text("pending change\n", encoding="utf-8")

    assert run_branch_guard(repo, cfg).status == "pass"
    _git(repo, "tag", "alpha-1")
    assert run_branch_guard(repo, cfg).status == "pass"
    _git(repo, "tag", "v0.1.0")
    fail_result = run_branch_guard(repo, cfg)
    assert fail_result.status == "fail"
    assert fail_result.findings[0].rule == "protected-branch"
    assert list_matching_tags(repo, "v*") == ["v0.1.0"]

    # Clean main passes even after matching tag exists.
    dirty_file.unlink()
    assert run_branch_guard(repo, cfg).status == "pass"

    with pytest.raises(GitError):
        list_matching_tags(repo, "--all")
    with pytest.raises(GitError):
        list_matching_tags(repo, " v* ")
    with pytest.raises(ConfigError):
        run_init(repo, protect_after_tag="--bad", force=True)

    # Malformed [git] config fails strictly.
    (repo / "goat").mkdir(exist_ok=True)
    (repo / "goat" / "config.toml").write_text(
        'version = 2\n[git]\nprotect_branches = ["main"]\nprotect_after_tag = "--bad"\n',
        encoding="utf-8",
    )
    with pytest.raises(ConfigError):
        load_config(repo)
    assert baa_main(["-C", str(repo), "check", "--only", "branch-guard"]) == 2


def test_branch_guard_passes_non_git_directory(tmp_path: Path) -> None:
    non_git = tmp_path / "plain"
    non_git.mkdir()
    cfg = _make_config(protect_branches=("main", "master"))
    assert run_branch_guard(non_git, cfg).status == "pass"


def test_tracks_health_passes_done_and_fails_stale_and_error(tmp_path: Path) -> None:
    repo = tmp_path / "tracks"
    head_sha = _init_repo(repo)
    cfg = _make_config()

    done_dir = repo / "goat" / "tracks" / "build" / "2026-12-28-done"
    (done_dir / "runs").mkdir(parents=True)
    plan_bytes = b"# Done\n\n## Scope\nShip.\n"
    (done_dir / "plan.md").write_bytes(plan_bytes)
    plan_sha = hashlib.sha256(plan_bytes).hexdigest()[:8]
    (done_dir / "runs" / "2026-12-28_agent.md").write_text(
        f"Plan-SHA: {plan_sha}\nResult: pass\nActor: agent\nCommit: {head_sha}\n",
        encoding="utf-8",
    )
    assert run_tracks_health(repo, cfg).status == "pass"

    stale_dir = repo / "goat" / "tracks" / "build" / "2026-12-28-stale"
    (stale_dir / "runs").mkdir(parents=True)
    (stale_dir / "plan.md").write_text("# Stale\n\n## Scope\nChanged.\n", encoding="utf-8")
    (stale_dir / "runs" / "2026-12-28_agent.md").write_text(
        "Plan-SHA: 00000000\nResult: pass\nActor: agent\nCommit: -\n",
        encoding="utf-8",
    )
    err_dir = repo / "goat" / "tracks" / "build" / "2026-12-28-err"
    err_dir.mkdir(parents=True)

    result = run_tracks_health(repo, cfg)
    assert result.status == "fail"
    rules = {finding.rule for finding in result.findings}
    assert rules == {"track-stale", "track-error"}


def test_work_item_guard_parity_and_behavior(tmp_path: Path) -> None:
    assert PACK_WORK_ITEM_GUARD.read_bytes() == GEAR_WORK_ITEM_GUARD.read_bytes()

    repo = tmp_path / "guard"
    _init_repo(repo)
    script = repo / "goat" / "gear" / "04_work_item_guard.py"
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_bytes(PACK_WORK_ITEM_GUARD.read_bytes())
    _git(repo, "add", ".")
    _git(repo, "commit", "--no-verify", "-m", "chore: install work item guard")

    def run_guard() -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(script)],
            cwd=repo,
            shell=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )

    # 2 files under src/ -> pass.
    (repo / "src").mkdir()
    (repo / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")
    (repo / "src" / "b.py").write_text("x = 2\n", encoding="utf-8")
    assert run_guard().returncode == 0

    # 3 files under src/ with no track -> fail.
    (repo / "src" / "c.py").write_text("x = 3\n", encoding="utf-8")
    fail_proc = run_guard()
    assert fail_proc.returncode == 1
    assert "[FAIL] work-item-guard:" in fail_proc.stderr

    # Adding plan.md under goat/tracks/ -> pass.
    plan = repo / "goat" / "tracks" / "build" / "2026-12-28-demo" / "plan.md"
    plan.parent.mkdir(parents=True, exist_ok=True)
    plan.write_text("# Demo\n", encoding="utf-8")
    assert run_guard().returncode == 0

    # Closed track committed -> 3 new src/ edits fail again.
    _git(repo, "add", "goat/tracks")
    _git(repo, "commit", "--no-verify", "-m", "docs: add plan")
    closed_sha = _git(repo, "rev-parse", "HEAD").stdout.strip()
    run_file = plan.parent / "runs" / "2026-12-28_agent.md"
    run_file.parent.mkdir(parents=True, exist_ok=True)
    run_file.write_text(
        f"Result: pass\nActor: agent\nCommit: {closed_sha}\n",
        encoding="utf-8",
    )
    _git(repo, "add", "goat/tracks")
    _git(repo, "commit", "--no-verify", "-m", "docs: close plan")
    assert run_guard().returncode == 1

    # Lab item closed via Outcome: confirmed and Commit: - stays closed.
    (repo / "goat" / "config.toml").write_text(
        "version = 2\n[capabilities]\nspecs = false\nbriefs = true\nliterature = true\n",
        encoding="utf-8",
    )
    lab_run = repo / "goat" / "tracks" / "lab" / "2026-12-28-exp" / "runs" / "01.md"
    lab_run.parent.mkdir(parents=True, exist_ok=True)
    (lab_run.parent.parent / "plan.md").write_text("# Exp\n", encoding="utf-8")
    lab_run.write_text("Outcome: confirmed\nCommit: -\n", encoding="utf-8")
    _git(repo, "add", "goat/config.toml", "goat/tracks")
    _git(repo, "commit", "--no-verify", "-m", "docs: close lab exp")
    assert run_guard().returncode == 1

    # Result: fail with valid commit SHA remains open -> allows edit.
    fail_run = plan.parent / "runs" / "2026-12-29_fail.md"
    fail_run.write_text(
        f"Result: fail\nActor: agent\nCommit: {closed_sha}\n",
        encoding="utf-8",
    )
    _git(repo, "add", "goat/tracks")
    _git(repo, "commit", "--no-verify", "-m", "docs: add fail run")
    assert run_guard().returncode == 0

    # Result: pass with symbolic Commit: HEAD remains open -> allows edit.
    head_run = plan.parent / "runs" / "2026-12-30_head.md"
    head_run.write_text(
        "Result: pass\nActor: agent\nCommit: HEAD\n",
        encoding="utf-8",
    )
    _git(repo, "add", "goat/tracks")
    _git(repo, "commit", "--no-verify", "-m", "docs: add symbolic head run")
    assert run_guard().returncode == 0

    # Corrupt UTF-8 run file returns exit 2.
    bad_run = plan.parent / "runs" / "2026-12-31_bad.md"
    bad_run.write_bytes(b"\xff\xfe\x00")
    _git(repo, "add", "goat/tracks")
    _git(repo, "commit", "--no-verify", "-m", "docs: add corrupt run")
    assert run_guard().returncode == 2


def test_work_item_guard_log_track_steps_open_and_closed(tmp_path: Path) -> None:
    assert PACK_WORK_ITEM_GUARD.read_bytes() == GEAR_WORK_ITEM_GUARD.read_bytes()

    repo = tmp_path / "guard_steps"
    _init_repo(repo)
    script = repo / "goat" / "gear" / "04_work_item_guard.py"
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_bytes(PACK_WORK_ITEM_GUARD.read_bytes())
    (repo / "src").mkdir()
    for name in ("a.py", "b.py", "c.py"):
        (repo / "src" / name).write_text("x = 1\n", encoding="utf-8")

    survey_dir = repo / "goat" / "tracks" / "survey" / "2026-12-29-lit"
    survey_dir.mkdir(parents=True, exist_ok=True)
    (survey_dir / "topic.md").write_text("# Lit\n", encoding="utf-8")
    step_open = survey_dir / "steps" / "01.md"
    step_open.parent.mkdir(parents=True, exist_ok=True)
    step_open.write_text("Type: search\nActor: agent\n", encoding="utf-8")
    _git(repo, "add", "goat/gear", "goat/tracks")
    _git(repo, "commit", "--no-verify", "-m", "docs: add open survey step")

    def run_guard() -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(script)],
            cwd=repo,
            shell=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )

    assert run_guard().returncode == 0

    step_closed = survey_dir / "steps" / "02.md"
    step_closed.write_text("Type: complete\nActor: agent\nCommit: -\n", encoding="utf-8")
    _git(repo, "add", "goat/tracks")
    _git(repo, "commit", "--no-verify", "-m", "docs: close survey step")
    assert run_guard().returncode == 1

    # Legacy notes/ directory does not reopen a closed log track once steps/ is checked.
    legacy_open = survey_dir / "notes" / "03.md"
    legacy_open.parent.mkdir(parents=True, exist_ok=True)
    legacy_open.write_text("Type: search\nActor: agent\n", encoding="utf-8")
    _git(repo, "add", "goat/tracks")
    _git(repo, "commit", "--no-verify", "-m", "docs: add legacy notes entry")
    assert run_guard().returncode == 1


def test_tracks_health_fails_on_ownership_overlap(tmp_path: Path) -> None:
    repo = tmp_path / "overlap"
    _init_repo(repo)
    cfg = _make_config()
    p1 = repo / "goat" / "tracks" / "build" / "one" / "plan.md"
    p2 = repo / "goat" / "tracks" / "build" / "two" / "plan.md"
    p1.parent.mkdir(parents=True)
    p2.parent.mkdir(parents=True)
    p1.write_text("# One\n\nOwns: src/core/\n", encoding="utf-8")
    p2.write_text("# Two\n\nOwns: src/core/fs.py\n", encoding="utf-8")

    result = run_tracks_health(repo, cfg)
    assert result.status == "fail"
    assert any(f.rule == "track-ownership-overlap" for f in result.findings)


def test_tracks_health_require_owns_flags_active_missing_only(tmp_path: Path) -> None:
    repo = tmp_path / "req_owns"
    head_sha = _init_repo(repo)
    cfg = BaaConfig(
        version=2,
        budgets=BudgetsConfig(),
        dag=DagConfig(),
        protected=ProtectedConfig(),
        camp=CampConfig(),
        commands=CommandsConfig(),
        tracks=TracksConfig(require_owns=True),
    )

    done_dir = repo / "goat" / "tracks" / "build" / "done-no-owns"
    (done_dir / "runs").mkdir(parents=True)
    done_plan = b"# Done\n"
    (done_dir / "plan.md").write_bytes(done_plan)
    done_sha = hashlib.sha256(done_plan).hexdigest()[:8]
    (done_dir / "runs" / "01.md").write_text(
        f"Plan-SHA: {done_sha}\nResult: pass\nActor: dev\nCommit: {head_sha}\n",
        encoding="utf-8",
    )
    assert run_tracks_health(repo, cfg).status == "pass"

    open_plan = repo / "goat" / "tracks" / "build" / "active-plan" / "plan.md"
    open_plan.parent.mkdir(parents=True)
    open_plan.write_text("# Active\n", encoding="utf-8")
    open_issue = repo / "goat" / "tracks" / "debug" / "active-bug" / "issue.md"
    open_issue.parent.mkdir(parents=True)
    open_issue.write_text("# Bug\n", encoding="utf-8")

    failed = run_tracks_health(repo, cfg)
    assert failed.status == "fail"
    missing_paths = {f.path for f in failed.findings if f.rule == "track-missing-owns"}
    assert missing_paths == {
        "goat/tracks/build/active-plan",
        "goat/tracks/debug/active-bug",
    }

    open_plan.write_text("# Active\n\nOwns: src/a/\n", encoding="utf-8")
    open_issue.write_text("# Bug\n\nOwns: src/b/\n", encoding="utf-8")
    assert run_tracks_health(repo, cfg).status == "pass"


def test_work_item_guard_base_ref_and_owns_scoping(tmp_path: Path) -> None:
    assert PACK_WORK_ITEM_GUARD.read_bytes() == GEAR_WORK_ITEM_GUARD.read_bytes()

    repo = tmp_path / "guard_owns"
    _init_repo(repo, branch="main")
    script = repo / "goat" / "gear" / "04_work_item_guard.py"
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_bytes(PACK_WORK_ITEM_GUARD.read_bytes())
    plan_a = repo / "goat" / "tracks" / "build" / "member-a" / "plan.md"
    plan_a.parent.mkdir(parents=True, exist_ok=True)
    plan_a.write_text("# Member A\n\nOwns: src/a/\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "--no-verify", "-m", "chore: baseline with scoped open track")

    def run_guard(*, base_ref: str | None = None) -> subprocess.CompletedProcess[str]:
        env = dict(os.environ)
        env.pop("GOAT_BASE_REF", None)
        if base_ref is not None:
            env["GOAT_BASE_REF"] = base_ref
        return subprocess.run(
            [sys.executable, str(script)],
            cwd=repo,
            env=env,
            shell=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )

    # Feature branch commits 3 files under src/b/ (outside member-a's Owns: src/a/).
    _git(repo, "switch", "-c", "feat/member-b")
    (repo / "src" / "b").mkdir(parents=True)
    for name in ("1.py", "2.py", "3.py"):
        (repo / "src" / "b" / name).write_text("x = 1\n", encoding="utf-8")
    _git(repo, "add", "src/b")
    _git(repo, "commit", "--no-verify", "-m", "feat: member b edits")

    assert run_guard().returncode == 0
    fail_pr = run_guard(base_ref="main")
    assert fail_pr.returncode == 1
    assert "outside active tracks' Owns paths" in fail_pr.stderr

    # Files covered by member-a's Owns: pass even with GOAT_BASE_REF=main.
    _git(repo, "switch", "main")
    _git(repo, "switch", "-c", "feat/member-a")
    (repo / "src" / "a").mkdir(parents=True)
    for name in ("1.py", "2.py", "3.py"):
        (repo / "src" / "a" / name).write_text("x = 1\n", encoding="utf-8")
    _git(repo, "add", "src/a")
    _git(repo, "commit", "--no-verify", "-m", "feat: member a edits")
    assert run_guard(base_ref="main").returncode == 0

    # Adding a legacy unscoped open track allows edits to src/b/ again.
    _git(repo, "switch", "feat/member-b")
    legacy_plan = repo / "goat" / "tracks" / "build" / "legacy" / "plan.md"
    legacy_plan.parent.mkdir(parents=True, exist_ok=True)
    legacy_plan.write_text("# Legacy unscoped\n", encoding="utf-8")
    _git(repo, "add", "goat/tracks")
    _git(repo, "commit", "--no-verify", "-m", "docs: add legacy track")
    assert run_guard(base_ref="main").returncode == 0

    # Invalid GOAT_BASE_REF returns exit 2.
    assert run_guard(base_ref="--bad").returncode == 2
    assert run_guard(base_ref="missing-ref-xyz").returncode == 2


def test_work_item_guard_enforces_owns_on_track_creating_pr_and_doublestar(
    tmp_path: Path,
) -> None:
    assert PACK_WORK_ITEM_GUARD.read_bytes() == GEAR_WORK_ITEM_GUARD.read_bytes()

    repo = tmp_path / "guard_pr_owns"
    _init_repo(repo, branch="main")
    script = repo / "goat" / "gear" / "04_work_item_guard.py"
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_bytes(PACK_WORK_ITEM_GUARD.read_bytes())
    plan_a = repo / "goat" / "tracks" / "build" / "member-a" / "plan.md"
    plan_a.parent.mkdir(parents=True, exist_ok=True)
    plan_a.write_text("# Member A\n\nOwns: src/a/**/*.py\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "--no-verify", "-m", "chore: baseline")

    def run_guard(*, base_ref: str = "main") -> subprocess.CompletedProcess[str]:
        env = dict(os.environ)
        env["GOAT_BASE_REF"] = base_ref
        return subprocess.run(
            [sys.executable, str(script)],
            cwd=repo,
            env=env,
            shell=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )

    # PR creates plan.md with Owns: src/b/ but edits 3 files in src/c/ -> FAIL.
    _git(repo, "switch", "-c", "feat/bypass-attempt")
    plan_b = repo / "goat" / "tracks" / "build" / "member-b" / "plan.md"
    plan_b.parent.mkdir(parents=True, exist_ok=True)
    plan_b.write_text("# Member B\n\nOwns: src/b/\n", encoding="utf-8")
    (repo / "src" / "c").mkdir(parents=True)
    for name in ("1.py", "2.py", "3.py"):
        (repo / "src" / "c" / name).write_text("x = 1\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "--no-verify", "-m", "feat: out of scope edits with new plan")
    fail_bypass = run_guard()
    assert fail_bypass.returncode == 1
    assert "outside active tracks' Owns paths" in fail_bypass.stderr

    # PR creates and closes build/closed-b (Owns: src/b/) with 3 src/b/ files -> PASS.
    _git(repo, "switch", "main")
    _git(repo, "switch", "-c", "feat/closed-b")
    plan_cb = repo / "goat" / "tracks" / "build" / "closed-b" / "plan.md"
    plan_cb.parent.mkdir(parents=True, exist_ok=True)
    plan_cb.write_text("# Closed B\n\nOwns: src/b/\n", encoding="utf-8")
    (repo / "src" / "b").mkdir(parents=True)
    for name in ("1.py", "2.py", "3.py"):
        (repo / "src" / "b" / name).write_text("x = 1\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "--no-verify", "-m", "feat: member b changes")
    cb_sha = _git(repo, "rev-parse", "HEAD").stdout.strip()
    run_cb = plan_cb.parent / "runs" / "2026-12-30_000000_000001_b.md"
    run_cb.parent.mkdir(parents=True, exist_ok=True)
    run_cb.write_text(f"Result: pass\nActor: b\nCommit: {cb_sha}\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "--no-verify", "-m", "docs: close member b")
    assert run_guard().returncode == 0

    # /**/ glob matches 0 subdirectories (src/a/1.py) and nested files (src/a/sub/2.py).
    _git(repo, "switch", "main")
    _git(repo, "switch", "-c", "feat/glob-a")
    (repo / "src" / "a" / "sub").mkdir(parents=True)
    (repo / "src" / "a" / "1.py").write_text("x = 1\n", encoding="utf-8")
    (repo / "src" / "a" / "2.py").write_text("x = 2\n", encoding="utf-8")
    (repo / "src" / "a" / "sub" / "3.py").write_text("x = 3\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "--no-verify", "-m", "feat: glob covered files")
    assert run_guard().returncode == 0

    # Leading **/ glob matches root-depth and nested targets.
    _git(repo, "switch", "main")
    _git(repo, "switch", "-c", "feat/leading-glob")
    plan_a.write_text("# Member A\n\nOwns: **/target.py\n", encoding="utf-8")
    (repo / "src" / "target.py").parent.mkdir(parents=True, exist_ok=True)
    (repo / "src" / "target.py").write_text("x = 1\n", encoding="utf-8")
    (repo / "src" / "x").mkdir(parents=True, exist_ok=True)
    (repo / "src" / "x" / "target.py").write_text("x = 2\n", encoding="utf-8")
    (repo / "src" / "y").mkdir(parents=True, exist_ok=True)
    (repo / "src" / "y" / "target.py").write_text("x = 3\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "--no-verify", "-m", "feat: leading doublestar glob")
    assert run_guard().returncode == 0


def test_work_item_guard_scopes_to_touched_track_and_blocks_small_escape(
    tmp_path: Path,
) -> None:
    assert PACK_WORK_ITEM_GUARD.read_bytes() == GEAR_WORK_ITEM_GUARD.read_bytes()

    repo = tmp_path / "guard_scoped"
    _init_repo(repo, branch="main")
    script = repo / "goat" / "gear" / "04_work_item_guard.py"
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_bytes(PACK_WORK_ITEM_GUARD.read_bytes())
    plan_a = repo / "goat" / "tracks" / "build" / "member-a" / "plan.md"
    plan_a.parent.mkdir(parents=True, exist_ok=True)
    plan_a.write_text("# Member A\n\nOwns: src/a/\n", encoding="utf-8")
    legacy = repo / "goat" / "tracks" / "build" / "legacy" / "plan.md"
    legacy.parent.mkdir(parents=True, exist_ok=True)
    legacy.write_text("# Legacy unscoped\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "--no-verify", "-m", "chore: baseline with member-a and legacy")

    def run_guard(*, base_ref: str = "main") -> subprocess.CompletedProcess[str]:
        env = dict(os.environ)
        env["GOAT_BASE_REF"] = base_ref
        return subprocess.run(
            [sys.executable, str(script)],
            cwd=repo,
            env=env,
            shell=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )

    # PR touches member-b (Owns: src/b/) and edits 1 file inside member-a's src/a/ -> FAIL.
    _git(repo, "switch", "-c", "feat/member-b-escape")
    plan_b = repo / "goat" / "tracks" / "build" / "member-b" / "plan.md"
    plan_b.parent.mkdir(parents=True, exist_ok=True)
    plan_b.write_text("# Member B\n\nOwns: src/b/\n", encoding="utf-8")
    (repo / "src" / "a").mkdir(parents=True, exist_ok=True)
    (repo / "src" / "a" / "leak.py").write_text("x = 1\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "--no-verify", "-m", "feat: cross-owner 1-file edit")
    fail_proc = run_guard()
    assert fail_proc.returncode == 1
    assert "src/a/leak.py" in fail_proc.stderr

    # Replace leak with 1 file inside src/b/ -> PASS.
    _git(repo, "rm", "src/a/leak.py")
    (repo / "src" / "b").mkdir(parents=True, exist_ok=True)
    (repo / "src" / "b" / "ok.py").write_text("x = 1\n", encoding="utf-8")
    _git(repo, "add", "src/b/ok.py")
    _git(repo, "commit", "--no-verify", "-m", "fix: keep edit inside src/b")
    assert run_guard().returncode == 0


def test_tracks_health_require_owns_enforces_diff_scope(tmp_path: Path) -> None:
    repo = tmp_path / "core_owns"
    _init_repo(repo, branch="main")
    cfg = BaaConfig(
        version=2,
        budgets=BudgetsConfig(),
        dag=DagConfig(),
        protected=ProtectedConfig(),
        camp=CampConfig(),
        commands=CommandsConfig(),
        tracks=TracksConfig(require_owns=True),
    )

    # No active/touched tracks: <= 2 files pass (tiny edit), > 2 files fail.
    (repo / "experiments").mkdir()
    (repo / "experiments" / "one.py").write_text("x = 1\n", encoding="utf-8")
    (repo / "experiments" / "two.py").write_text("x = 2\n", encoding="utf-8")
    assert run_tracks_health(repo, cfg).status == "pass"
    (repo / "experiments" / "three.py").write_text("x = 3\n", encoding="utf-8")
    tiny_fail = run_tracks_health(repo, cfg)
    assert tiny_fail.status == "fail"
    assert any(f.rule == "track-owns-violation" for f in tiny_fail.findings)
    for name in ("one.py", "two.py", "three.py"):
        (repo / "experiments" / name).unlink()

    # Commit main with member-a (Owns: src/a/) and legacy (no Owns:).
    plan_a = repo / "goat" / "tracks" / "build" / "member-a" / "plan.md"
    plan_a.parent.mkdir(parents=True, exist_ok=True)
    plan_a.write_text("# Member A\n\nOwns: src/a/\n", encoding="utf-8")
    legacy = repo / "goat" / "tracks" / "build" / "legacy" / "plan.md"
    legacy.parent.mkdir(parents=True, exist_ok=True)
    legacy.write_text("# Legacy unscoped\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "--no-verify", "-m", "chore: baseline tracks")

    # Branch PR touches member-b (Owns: src/b/) and edits 1 file in src/a/ -> FAIL.
    _git(repo, "switch", "-c", "feat/member-b")
    plan_b = repo / "goat" / "tracks" / "build" / "member-b" / "plan.md"
    plan_b.parent.mkdir(parents=True, exist_ok=True)
    plan_b.write_text("# Member B\n\nOwns: src/b/\n", encoding="utf-8")
    (repo / "src" / "a").mkdir(parents=True, exist_ok=True)
    (repo / "src" / "a" / "leak.py").write_text("x = 1\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "--no-verify", "-m", "feat: out of scope edit")
    cross_fail = run_tracks_health(repo, cfg, base="main")
    assert cross_fail.status == "fail"
    assert any(
        f.rule == "track-owns-violation" and f.path == "src/a/leak.py"
        for f in cross_fail.findings
    )

    # Also catches 1-file out-of-scope edit in non-src/ path (experiments/run.py).
    (repo / "experiments" / "run.py").write_text("y = 1\n", encoding="utf-8")
    non_src_fail = run_tracks_health(repo, cfg, base="main")
    assert any(
        f.rule == "track-owns-violation" and f.path == "experiments/run.py"
        for f in non_src_fail.findings
    )
    (repo / "experiments" / "run.py").unlink()

    # Keep edit inside src/b/ -> zero track-owns-violation (legacy still emits missing-owns).
    _git(repo, "rm", "src/a/leak.py")
    (repo / "src" / "b").mkdir(parents=True, exist_ok=True)
    (repo / "src" / "b" / "ok.py").write_text("x = 1\n", encoding="utf-8")
    _git(repo, "add", "src/b/ok.py")
    _git(repo, "commit", "--no-verify", "-m", "fix: keep inside src/b")
    scoped_ok = run_tracks_health(repo, cfg, base="main")
    assert not any(f.rule == "track-owns-violation" for f in scoped_ok.findings)
    assert any(
        f.rule == "track-missing-owns" and f.path == "goat/tracks/build/legacy"
        for f in scoped_ok.findings
    )

    # Closing a track without Owns: in a PR fails track-owns-violation; with Owns: passes.
    _git(repo, "switch", "main")
    _git(repo, "switch", "-c", "feat/close-no-owns")
    closed_plan = repo / "goat" / "tracks" / "build" / "closed-no-owns" / "plan.md"
    closed_plan.parent.mkdir(parents=True, exist_ok=True)
    closed_bytes = b"# Closed without owns\n"
    closed_plan.write_bytes(closed_bytes)
    (repo / "experiments").mkdir(parents=True, exist_ok=True)
    (repo / "experiments" / "exp.py").write_text("z = 1\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "--no-verify", "-m", "feat: work for closed track")
    c_sha = _git(repo, "rev-parse", "HEAD").stdout.strip()
    closed_run = closed_plan.parent / "runs" / "2026-12-31_000000_000001_dev.md"
    closed_run.parent.mkdir(parents=True, exist_ok=True)
    p_hash = hashlib.sha256(closed_bytes).hexdigest()[:8]
    closed_run.write_text(
        f"Plan-SHA: {p_hash}\nActor: dev\nResult: pass\nCommit: {c_sha}\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "--no-verify", "-m", "docs: close unscoped track")
    close_fail = run_tracks_health(repo, cfg, base="main")
    assert close_fail.status == "fail"
    assert any(
        f.rule == "track-owns-violation" and f.path == "experiments/exp.py"
        for f in close_fail.findings
    )

    _git(repo, "switch", "main")
    _git(repo, "switch", "-c", "feat/close-with-owns")
    scoped_plan = repo / "goat" / "tracks" / "build" / "closed-with-owns" / "plan.md"
    scoped_plan.parent.mkdir(parents=True, exist_ok=True)
    scoped_bytes = b"# Closed with owns\n\nOwns: experiments/\n"
    scoped_plan.write_bytes(scoped_bytes)
    (repo / "experiments").mkdir(parents=True, exist_ok=True)
    (repo / "experiments" / "exp.py").write_text("z = 2\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "--no-verify", "-m", "feat: work for scoped closed track")
    s_sha = _git(repo, "rev-parse", "HEAD").stdout.strip()
    scoped_run = scoped_plan.parent / "runs" / "2026-12-31_000000_000001_dev.md"
    scoped_run.parent.mkdir(parents=True, exist_ok=True)
    s_hash = hashlib.sha256(scoped_bytes).hexdigest()[:8]
    scoped_run.write_text(
        f"Plan-SHA: {s_hash}\nActor: dev\nResult: pass\nCommit: {s_sha}\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "--no-verify", "-m", "docs: close scoped track")
    close_ok = run_tracks_health(repo, cfg, base="main")
    assert not any(f.rule == "track-owns-violation" for f in close_ok.findings)
