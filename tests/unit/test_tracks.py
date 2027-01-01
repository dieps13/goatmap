"""Unit tests for baa.core.tracks append-only goat/tracks/{build,debug}/ inspection."""

import hashlib
import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest

from baa.core import SafetyError, TracksConfig, find_ownership_overlaps, inspect_tracks, run_git


def _init_git_commit(repo_root: Path) -> str:
    subprocess.run(["git", "init"], cwd=repo_root, shell=False, check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"],
        cwd=repo_root,
        shell=False,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "Test User"],
        cwd=repo_root,
        shell=False,
        check=True,
        capture_output=True,
    )
    (repo_root / "README.md").write_text("# Demo\n", encoding="utf-8")
    subprocess.run(
        ["git", "add", "README.md"], cwd=repo_root, shell=False, check=True, capture_output=True
    )
    subprocess.run(
        ["git", "commit", "-m", "feat: initial"],
        cwd=repo_root,
        shell=False,
        check=True,
        capture_output=True,
    )
    return run_git(repo_root, ["rev-parse", "--short", "HEAD"]).stdout.strip()


def _write_build_plan(repo_root: Path, item_id: str, content: str) -> str:
    path = repo_root / "goat" / "tracks" / "build" / item_id / "plan.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = content.encode("utf-8")
    path.write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()[:8]


def _write_run(repo_root: Path, item_id: str, filename: str, content: str) -> None:
    path = repo_root / "goat" / "tracks" / "build" / item_id / "runs" / filename
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _write_debug_issue(repo_root: Path, item_id: str, content: str) -> None:
    path = repo_root / "goat" / "tracks" / "debug" / item_id / "issue.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _write_debug_step(repo_root: Path, item_id: str, filename: str, content: str) -> None:
    path = repo_root / "goat" / "tracks" / "debug" / item_id / "steps" / filename
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def test_inspect_tracks_empty_when_absent(tmp_path: Path) -> None:
    assert inspect_tracks(tmp_path) == []


def test_build_track_derives_ready_blocked_in_progress_stale_done(tmp_path: Path) -> None:
    sha = _init_git_commit(tmp_path)

    done_sha = _write_build_plan(tmp_path, "01-done", "# Done\n\n## Goal\nDone.\n")
    _write_run(
        tmp_path,
        "01-done",
        "20261224-1000_dev_a1b2.md",
        f"- **Plan-SHA:** {done_sha}\n- **Actor:** dev\n- **Result:** pass\n- **Commit:** {sha}\n",
    )

    _write_build_plan(
        tmp_path,
        "02-ready",
        "# Ready\n\nDepends-On: 01-done\n\n## Goal\nUnblocked.\n",
    )

    in_prog_sha = _write_build_plan(
        tmp_path,
        "03-inprog",
        "# In Progress\n\n## Goal\nWIP.\n",
    )
    _write_run(
        tmp_path,
        "03-inprog",
        "20261224-1005_agent_c3d4.md",
        f"Plan-SHA: {in_prog_sha}\nActor: agent\nResult: pass\nCommit: -\n",
    )

    _write_build_plan(
        tmp_path,
        "04-blocked",
        "# Blocked\n\n- **Depends-On:** 03-inprog\n\n## Goal\nWait.\n",
    )

    _write_build_plan(tmp_path, "05-stale", "# Stale\n\n## Goal\nEdited plan.\n")
    _write_run(
        tmp_path,
        "05-stale",
        "20261224-1010_agent_e5f6.md",
        f"Plan-SHA: deadbeef\nActor: agent\nResult: pass\nCommit: {sha}\n",
    )

    fake_commit_sha = _write_build_plan(tmp_path, "06-fake-commit", "# Fake\n\n## Goal\nTest.\n")
    _write_run(
        tmp_path,
        "06-fake-commit",
        "20261224-1015_agent_0001.md",
        f"Plan-SHA: {fake_commit_sha}\nActor: agent\nResult: pass\nCommit: 1234567deadbeef\n",
    )

    by_id = {item.item_id: item for item in inspect_tracks(tmp_path)}
    assert by_id["01-done"].status == "DONE"
    assert by_id["02-ready"].status == "READY"
    assert by_id["03-inprog"].status == "IN_PROGRESS"
    assert by_id["04-blocked"].status == "BLOCKED"
    assert by_id["05-stale"].status == "STALE"
    assert by_id["06-fake-commit"].status == "IN_PROGRESS"
    assert "not found in git" in by_id["06-fake-commit"].detail


def test_build_track_flags_status_line_missing_dep_and_cycle(tmp_path: Path) -> None:
    _write_build_plan(tmp_path, "bad-status", "- **Status:** DONE\n\n## Goal\nNo.\n")
    _write_build_plan(tmp_path, "fenced-ok", "# Ok\n```md\nStatus: example\n```\n")
    _write_build_plan(tmp_path, "missing-dep", "Depends-On: ghost\n\n## Goal\nNo.\n")
    _write_build_plan(tmp_path, "cyc-a", "Depends-On: cyc-b\n\n## Goal\nA.\n")
    _write_build_plan(tmp_path, "cyc-b", "Depends-On: cyc-a\n\n## Goal\nB.\n")
    (tmp_path / "goat" / "tracks" / "build" / "no-plan").mkdir(parents=True)

    by_id = {item.item_id: item for item in inspect_tracks(tmp_path)}
    assert by_id["bad-status"].status == "ERROR"
    assert by_id["fenced-ok"].status == "READY"
    assert by_id["missing-dep"].status == "ERROR"
    assert by_id["cyc-a"].status == "ERROR"
    assert by_id["cyc-b"].status == "ERROR"
    assert by_id["no-plan"].status == "ERROR"


def test_debug_track_states_and_errors(tmp_path: Path) -> None:
    sha = _init_git_commit(tmp_path)

    _write_debug_issue(tmp_path, "01-open", "# Open\n\n## Symptom\nBoom.\n")

    _write_debug_issue(tmp_path, "02-inv", "# Inv\n\n## Symptom\nFlaky.\n")
    _write_debug_step(
        tmp_path,
        "02-inv",
        "20261224-1100_dev_1111.md",
        "Actor: dev\nType: repro\nCommit: -\n",
    )

    _write_debug_issue(tmp_path, "03-done", "# Done\n\n## Symptom\nFixed.\n")
    _write_debug_step(
        tmp_path,
        "03-done",
        "20261224-1105_dev_2222.md",
        f"Actor: dev\nType: verified\nCommit: {sha}\n",
    )

    _write_debug_issue(tmp_path, "04-wontfix", "# Wontfix\n\n## Symptom\nExpected.\n")
    _write_debug_step(
        tmp_path,
        "04-wontfix",
        "20261224-1110_dev_3333.md",
        "Actor: dev\nType: wontfix\nCommit: -\n",
    )

    _write_debug_issue(tmp_path, "05-bad-commit", "# Bad\n\n## Symptom\nMissing sha.\n")
    _write_debug_step(
        tmp_path,
        "05-bad-commit",
        "20261224-1115_dev_4444.md",
        "Actor: dev\nType: verified\nCommit: badsha9999\n",
    )

    _write_debug_issue(tmp_path, "06-bad-type", "# Bad type\n")
    _write_debug_step(
        tmp_path,
        "06-bad-type",
        "20261224-1120_dev_5555.md",
        "Actor: dev\nType: magic\n",
    )

    _write_debug_issue(tmp_path, "07-status", "Status: OPEN\n# Bad\n")
    (tmp_path / "goat" / "tracks" / "debug" / "08-missing").mkdir(parents=True)

    by_id = {item.item_id: item for item in inspect_tracks(tmp_path)}
    assert by_id["01-open"].status == "OPEN"
    assert by_id["02-inv"].status == "INVESTIGATING"
    assert by_id["03-done"].status == "DONE"
    assert by_id["04-wontfix"].status == "DONE"
    assert by_id["05-bad-commit"].status == "INVESTIGATING"
    assert by_id["06-bad-type"].status == "ERROR"
    assert by_id["07-status"].status == "ERROR"
    assert by_id["08-missing"].status == "ERROR"


def test_inspect_tracks_refuses_non_dir_works_root(tmp_path: Path) -> None:
    goat_dir = tmp_path / "goat"
    goat_dir.mkdir()
    (goat_dir / "tracks").write_text("not a dir\n", encoding="utf-8")
    with pytest.raises(SafetyError, match="not a directory"):
        inspect_tracks(tmp_path)


def _write_plan(repo_root: Path, track: str, item_id: str, content: str) -> str:
    path = repo_root / "goat" / "tracks" / track / item_id / "plan.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = content.encode("utf-8")
    path.write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()[:8]


def _write_track_run(
    repo_root: Path, track: str, item_id: str, filename: str, content: str
) -> None:
    path = repo_root / "goat" / "tracks" / track / item_id / "runs" / filename
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _write_topic(repo_root: Path, track: str, item_id: str, content: str) -> None:
    path = repo_root / "goat" / "tracks" / track / item_id / "topic.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _write_track_step(
    repo_root: Path, track: str, item_id: str, filename: str, content: str
) -> None:
    path = repo_root / "goat" / "tracks" / track / item_id / "steps" / filename
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def test_lab_outcomes_survey_topics_and_cross_track_depends(tmp_path: Path) -> None:
    sha = _init_git_commit(tmp_path)
    lab_cfg = TracksConfig(
        plan_tracks=("lab", "deliver"),
        log_tracks=("survey",),
        lab_tracks=("lab",),
    )

    h1_sha = _write_plan(tmp_path, "lab", "01-confirmed", "# H1\n")
    _write_track_run(
        tmp_path,
        "lab",
        "01-confirmed",
        "01.md",
        f"Plan-SHA: {h1_sha}\nActor: dev\nOutcome: confirmed\nCommit: -\n",
    )

    h2_sha = _write_plan(tmp_path, "lab", "02-disproved", "# H2\n")
    _write_track_run(
        tmp_path,
        "lab",
        "02-disproved",
        "01.md",
        f"Plan-SHA: {h2_sha}\nActor: dev\nOutcome: disproved\n",
    )

    h3_sha = _write_plan(tmp_path, "lab", "03-inconclusive", "# H3\n")
    _write_track_run(
        tmp_path,
        "lab",
        "03-inconclusive",
        "01.md",
        f"Plan-SHA: {h3_sha}\nActor: dev\nOutcome: inconclusive\n",
    )

    h4_sha = _write_plan(tmp_path, "lab", "04-bad-commit", "# H4\n")
    _write_track_run(
        tmp_path,
        "lab",
        "04-bad-commit",
        "01.md",
        f"Plan-SHA: {h4_sha}\nActor: dev\nOutcome: confirmed\nCommit: deadbeef9999\n",
    )

    _write_plan(tmp_path, "lab", "05-stale", "# H5\n")
    _write_track_run(
        tmp_path,
        "lab",
        "05-stale",
        "01.md",
        "Plan-SHA: 00000000\nActor: dev\nOutcome: confirmed\n",
    )

    h6_sha = _write_plan(tmp_path, "lab", "06-bad-outcome", "# H6\n")
    _write_track_run(
        tmp_path,
        "lab",
        "06-bad-outcome",
        "01.md",
        f"Plan-SHA: {h6_sha}\nActor: dev\nOutcome: maybe\n",
    )

    h7_sha = _write_plan(tmp_path, "lab", "07-result-pass", "# H7\n")
    _write_track_run(
        tmp_path,
        "lab",
        "07-result-pass",
        "01.md",
        f"Plan-SHA: {h7_sha}\nActor: dev\nResult: pass\nCommit: {sha}\n",
    )

    h8_sha = _write_plan(tmp_path, "lab", "08-missing-both", "# H8\n")
    _write_track_run(
        tmp_path,
        "lab",
        "08-missing-both",
        "01.md",
        f"Plan-SHA: {h8_sha}\nActor: dev\n",
    )

    # Cross-track dependencies: bare and track-qualified.
    _write_plan(
        tmp_path,
        "deliver",
        "01-ready-bare",
        "# D1\n\nDepends-On: 01-confirmed\n",
    )
    _write_plan(
        tmp_path,
        "deliver",
        "02-blocked-qual",
        "# D2\n\nDepends-On: lab/03-inconclusive\n",
    )

    # Survey log track using topic.md and research step types.
    _write_topic(tmp_path, "survey", "01-open", "# Topic\n")
    _write_topic(tmp_path, "survey", "02-search", "# Topic\n")
    _write_track_step(
        tmp_path, "survey", "02-search", "01.md", "Actor: dev\nType: search\n"
    )
    _write_topic(tmp_path, "survey", "03-screen", "# Topic\n")
    _write_track_step(
        tmp_path, "survey", "03-screen", "01.md", "Actor: dev\nType: screen\n"
    )
    _write_topic(tmp_path, "survey", "04-extract", "# Topic\n")
    _write_track_step(
        tmp_path, "survey", "04-extract", "01.md", "Actor: dev\nType: extract\n"
    )
    _write_topic(tmp_path, "survey", "05-complete", "# Topic\n")
    _write_track_step(
        tmp_path,
        "survey",
        "05-complete",
        "01.md",
        f"Actor: dev\nType: complete\nCommit: {sha}\n",
    )
    _write_topic(tmp_path, "survey", "06-complete-bad-sha", "# Topic\n")
    _write_track_step(
        tmp_path,
        "survey",
        "06-complete-bad-sha",
        "01.md",
        "Actor: dev\nType: complete\nCommit: badsha1234\n",
    )
    _write_topic(tmp_path, "survey", "07-status", "Status: OPEN\n# Bad\n")
    (tmp_path / "goat" / "tracks" / "survey" / "08-empty").mkdir(parents=True)

    by_key = {(item.track, item.item_id): item for item in inspect_tracks(tmp_path, lab_cfg)}
    assert by_key[("lab", "01-confirmed")].status == "DONE"
    assert by_key[("lab", "02-disproved")].status == "DONE"
    assert by_key[("lab", "03-inconclusive")].status == "IN_PROGRESS"
    assert by_key[("lab", "04-bad-commit")].status == "IN_PROGRESS"
    assert "not found in git" in by_key[("lab", "04-bad-commit")].detail
    assert by_key[("lab", "05-stale")].status == "STALE"
    assert by_key[("lab", "06-bad-outcome")].status == "ERROR"
    assert by_key[("lab", "07-result-pass")].status == "DONE"
    assert by_key[("lab", "08-missing-both")].status == "ERROR"
    assert by_key[("deliver", "01-ready-bare")].status == "READY"
    assert by_key[("deliver", "02-blocked-qual")].status == "BLOCKED"
    assert by_key[("survey", "01-open")].status == "OPEN"
    assert by_key[("survey", "02-search")].status == "INVESTIGATING"
    assert by_key[("survey", "03-screen")].status == "INVESTIGATING"
    assert by_key[("survey", "04-extract")].status == "INVESTIGATING"
    assert by_key[("survey", "05-complete")].status == "DONE"
    assert by_key[("survey", "06-complete-bad-sha")].status == "INVESTIGATING"
    assert by_key[("survey", "07-status")].status == "ERROR"
    assert by_key[("survey", "08-empty")].status == "ERROR"


def test_cross_track_cycle_and_ambiguous_dep(tmp_path: Path) -> None:
    lab_cfg = TracksConfig(
        plan_tracks=("lab", "deliver"),
        log_tracks=(),
        lab_tracks=("lab",),
    )
    _write_plan(tmp_path, "lab", "cyc-a", "# A\n\nDepends-On: deliver/cyc-b\n")
    _write_plan(tmp_path, "deliver", "cyc-b", "# B\n\nDepends-On: lab/cyc-a\n")
    _write_plan(tmp_path, "lab", "dup", "# Lab dup\n")
    _write_plan(tmp_path, "deliver", "dup", "# Deliver dup\n")
    # Third track referencing bare "dup" is ambiguous.
    cfg3 = TracksConfig(
        plan_tracks=("lab", "deliver", "ops"),
        log_tracks=(),
        lab_tracks=("lab",),
    )
    _write_plan(tmp_path, "ops", "waiter", "# W\n\nDepends-On: dup\n")

    by_key = {(item.track, item.item_id): item for item in inspect_tracks(tmp_path, cfg3)}
    assert by_key[("lab", "cyc-a")].status == "ERROR"
    assert by_key[("deliver", "cyc-b")].status == "ERROR"
    assert "cycle" in by_key[("lab", "cyc-a")].detail.lower()
    assert by_key[("ops", "waiter")].status == "ERROR"
    assert "ambiguous" in by_key[("ops", "waiter")].detail.lower()
    assert lab_cfg.plan_tracks == ("lab", "deliver")


def test_lab_result_fallback_and_non_lab_rejection(tmp_path: Path) -> None:
    lab_cfg = TracksConfig(
        plan_tracks=("lab", "deliver"),
        log_tracks=(),
        lab_tracks=("lab",),
    )

    c_sha = _write_plan(tmp_path, "lab", "01-res-confirmed", "# C\n")
    _write_track_run(
        tmp_path,
        "lab",
        "01-res-confirmed",
        "01.md",
        f"Plan-SHA: {c_sha}\nActor: dev\nResult: confirmed\n",
    )

    d_sha = _write_plan(tmp_path, "lab", "02-res-disproved", "# D\n")
    _write_track_run(
        tmp_path,
        "lab",
        "02-res-disproved",
        "01.md",
        f"Plan-SHA: {d_sha}\nActor: dev\nResult: disproved\n",
    )

    i_sha = _write_plan(tmp_path, "lab", "03-res-inconclusive", "# I\n")
    _write_track_run(
        tmp_path,
        "lab",
        "03-res-inconclusive",
        "01.md",
        f"Plan-SHA: {i_sha}\nActor: dev\nResult: inconclusive\n",
    )

    b_sha = _write_plan(tmp_path, "lab", "04-bad-explicit-outcome", "# B\n")
    _write_track_run(
        tmp_path,
        "lab",
        "04-bad-explicit-outcome",
        "01.md",
        f"Plan-SHA: {b_sha}\nActor: dev\nOutcome: maybe\nResult: confirmed\n",
    )

    nl_sha = _write_plan(tmp_path, "deliver", "01-non-lab-confirmed", "# NL\n")
    _write_track_run(
        tmp_path,
        "deliver",
        "01-non-lab-confirmed",
        "01.md",
        f"Plan-SHA: {nl_sha}\nActor: dev\nResult: confirmed\n",
    )

    by_key = {(item.track, item.item_id): item for item in inspect_tracks(tmp_path, lab_cfg)}
    assert by_key[("lab", "01-res-confirmed")].status == "DONE"
    assert "outcome=confirmed" in by_key[("lab", "01-res-confirmed")].detail
    assert by_key[("lab", "02-res-disproved")].status == "DONE"
    assert "outcome=disproved" in by_key[("lab", "02-res-disproved")].detail
    assert by_key[("lab", "03-res-inconclusive")].status == "IN_PROGRESS"
    assert "outcome=inconclusive" in by_key[("lab", "03-res-inconclusive")].detail
    assert by_key[("lab", "04-bad-explicit-outcome")].status == "ERROR"
    assert "invalid Outcome 'maybe'" in by_key[("lab", "04-bad-explicit-outcome")].detail
    assert by_key[("deliver", "01-non-lab-confirmed")].status == "ERROR"


def test_tracks_reject_symbolic_commits_and_block_on_error_deps(tmp_path: Path) -> None:
    _init_git_commit(tmp_path)
    cfg = TracksConfig(
        plan_tracks=("build", "lab"),
        log_tracks=("debug",),
        lab_tracks=("lab",),
    )

    for ref in ("HEAD", "master", "main"):
        plan_sha = _write_plan(tmp_path, "build", f"ref-{ref}", "# Ref\n")
        _write_track_run(
            tmp_path,
            "build",
            f"ref-{ref}",
            "01.md",
            f"Plan-SHA: {plan_sha}\nActor: agent\nResult: pass\nCommit: {ref}\n",
        )
    lab_sha = _write_plan(tmp_path, "lab", "lab-head", "# Lab\n")
    _write_track_run(
        tmp_path,
        "lab",
        "lab-head",
        "01.md",
        f"Plan-SHA: {lab_sha}\nActor: agent\nOutcome: confirmed\nCommit: HEAD\n",
    )
    _write_debug_issue(tmp_path, "dbg-head", "# Dbg\n")
    _write_debug_step(
        tmp_path,
        "dbg-head",
        "01.md",
        "Actor: agent\nType: verified\nCommit: HEAD\n",
    )

    # Item with a valid run but unknown Depends-On becomes ERROR; dependent must be BLOCKED.
    err_sha = _write_plan(tmp_path, "build", "dep-err", "# Err\n\nDepends-On: ghost\n")
    _write_track_run(
        tmp_path,
        "build",
        "dep-err",
        "01.md",
        f"Plan-SHA: {err_sha}\nActor: agent\nResult: pass\nCommit: -\n",
    )
    _write_plan(tmp_path, "build", "dep-wait", "# Wait\n\nDepends-On: dep-err\n")

    by_key = {(item.track, item.item_id): item for item in inspect_tracks(tmp_path, cfg)}
    for ref in ("HEAD", "master", "main"):
        assert by_key[("build", f"ref-{ref}")].status == "IN_PROGRESS"
    assert by_key[("lab", "lab-head")].status == "IN_PROGRESS"
    assert by_key[("debug", "dbg-head")].status == "INVESTIGATING"
    assert by_key[("build", "dep-err")].status == "ERROR"
    assert by_key[("build", "dep-wait")].status == "BLOCKED"


def test_log_track_ignores_legacy_notes_dir_without_steps(tmp_path: Path) -> None:
    _write_debug_issue(tmp_path, "01-legacy-only", "# Legacy\n\n## Symptom\nOld dir.\n")
    legacy_file = (
        tmp_path / "goat" / "tracks" / "debug" / "01-legacy-only" / "notes" / "01.md"
    )
    legacy_file.parent.mkdir(parents=True, exist_ok=True)
    legacy_file.write_text("Actor: dev\nType: verified\nCommit: -\n", encoding="utf-8")

    initial = {item.item_id: item for item in inspect_tracks(tmp_path)}
    assert initial["01-legacy-only"].status == "OPEN"
    assert initial["01-legacy-only"].detail == "no steps yet"

    _write_debug_step(
        tmp_path, "01-legacy-only", "01.md", "Actor: dev\nType: repro\nCommit: -\n"
    )
    investigating = {item.item_id: item for item in inspect_tracks(tmp_path)}
    assert investigating["01-legacy-only"].status == "INVESTIGATING"

    _write_debug_step(
        tmp_path, "01-legacy-only", "02.md", "Actor: dev\nType: verified\nCommit: -\n"
    )
    closed = {item.item_id: item for item in inspect_tracks(tmp_path)}
    assert closed["01-legacy-only"].status == "DONE"


def test_plan_track_depends_on_log_tracks(tmp_path: Path) -> None:
    cfg = TracksConfig(
        plan_tracks=("build", "lab"),
        log_tracks=("survey", "debug"),
        lab_tracks=("lab",),
    )
    _write_topic(tmp_path, "survey", "lit-open", "# Lit\n")
    _write_topic(tmp_path, "survey", "lit-done", "# Lit Done\n")
    _write_track_step(
        tmp_path, "survey", "lit-done", "01.md", "Actor: dev\nType: complete\nCommit: -\n"
    )
    _write_debug_issue(tmp_path, "shared-id", "# Bug\n")
    _write_plan(tmp_path, "lab", "shared-id", "# Lab dup\n")
    _write_plan(tmp_path, "lab", "exp-wait", "# Wait\n\nDepends-On: survey/lit-open\n")
    _write_plan(tmp_path, "lab", "exp-ready", "# Ready\n\nDepends-On: lit-done\n")
    _write_plan(tmp_path, "build", "ambig", "# Ambig\n\nDepends-On: shared-id\n")

    by_key = {(item.track, item.item_id): item for item in inspect_tracks(tmp_path, cfg)}
    assert by_key[("lab", "exp-wait")].status == "BLOCKED"
    assert by_key[("lab", "exp-ready")].status == "READY"
    assert by_key[("build", "ambig")].status == "ERROR"
    assert "ambiguous" in by_key[("build", "ambig")].detail.lower()

    _write_track_step(
        tmp_path, "survey", "lit-open", "01.md", "Actor: dev\nType: complete\nCommit: -\n"
    )
    after = {(item.track, item.item_id): item for item in inspect_tracks(tmp_path, cfg)}
    assert after[("lab", "exp-wait")].status == "READY"


def test_commit_from_other_branch_not_ancestor_does_not_close_track(tmp_path: Path) -> None:
    def run_git(*args: str) -> str:
        proc = subprocess.run(
            ["git", *args],
            cwd=tmp_path,
            shell=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        return proc.stdout.strip()

    _init_git_commit(tmp_path)
    run_git("checkout", "-B", "main")
    run_git("checkout", "-b", "side")
    (tmp_path / "side.txt").write_text("side\n", encoding="utf-8")
    run_git("add", "side.txt")
    run_git("commit", "-m", "side commit")
    side_sha = run_git("rev-parse", "--short=7", "HEAD")

    run_git("checkout", "main")
    plan_sha = _write_plan(tmp_path, "build", "side-check", "# Side\n")
    _write_track_run(
        tmp_path,
        "build",
        "side-check",
        "01.md",
        f"Plan-SHA: {plan_sha}\nActor: dev\nResult: pass\nCommit: {side_sha}\n",
    )
    _write_debug_issue(tmp_path, "side-bug", "# Bug\n")
    _write_debug_step(
        tmp_path,
        "side-bug",
        "01.md",
        f"Actor: dev\nType: verified\nCommit: {side_sha}\n",
    )

    before = {item.item_id: item for item in inspect_tracks(tmp_path)}
    assert before["side-check"].status == "IN_PROGRESS"
    assert "not an ancestor of HEAD" in before["side-check"].detail
    assert before["side-bug"].status == "INVESTIGATING"
    assert "not an ancestor of HEAD" in before["side-bug"].detail

    run_git("merge", "--no-ff", "side", "-m", "merge side")
    after = {item.item_id: item for item in inspect_tracks(tmp_path)}
    assert after["side-check"].status == "DONE"
    assert after["side-bug"].status == "DONE"


def test_crlf_plan_sha_matches_lf_receipt(tmp_path: Path) -> None:
    sha = _init_git_commit(tmp_path)
    lf_bytes = b"# Cross OS\n\n## Goal\nMatch SHA.\n"
    lf_sha = hashlib.sha256(lf_bytes).hexdigest()[:8]
    plan_path = tmp_path / "goat" / "tracks" / "build" / "01-crlf" / "plan.md"
    plan_path.parent.mkdir(parents=True, exist_ok=True)
    plan_path.write_bytes(lf_bytes.replace(b"\n", b"\r\n"))
    _write_run(
        tmp_path,
        "01-crlf",
        "01.md",
        f"Plan-SHA: {lf_sha}\nActor: win\nResult: pass\nCommit: {sha}\n",
    )
    by_id = {item.item_id: item for item in inspect_tracks(tmp_path)}
    assert by_id["01-crlf"].status == "DONE"


def test_shallow_clone_and_tracked_commit_policy(tmp_path: Path) -> None:
    origin = tmp_path / "origin"
    origin.mkdir()

    def git(cwd: Path, *args: str) -> str:
        proc = subprocess.run(
            ["git", *args],
            cwd=cwd,
            shell=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        return proc.stdout.strip()

    old_sha = _init_git_commit(origin)
    git(origin, "checkout", "-B", "main")
    plan_sha = _write_plan(origin, "build", "hist", "# Hist\n")
    _write_track_run(
        origin,
        "build",
        "hist",
        "01.md",
        f"Plan-SHA: {plan_sha}\nActor: dev\nResult: pass\nCommit: {old_sha}\n",
    )
    git(origin, "add", ".")
    git(origin, "commit", "-m", "record historical done")
    (origin / "later.txt").write_text("later\n", encoding="utf-8")
    git(origin, "add", "later.txt")
    git(origin, "commit", "-m", "advance head")

    shallow = tmp_path / "shallow"
    git(tmp_path, "clone", "--depth", "1", origin.resolve().as_uri(), str(shallow))
    assert git(shallow, "rev-parse", "--is-shallow-repository") == "true"

    shallow_items = {item.item_id: item for item in inspect_tracks(shallow)}
    assert shallow_items["hist"].status == "DONE"

    # Uncommitted fake SHA and symbolic HEAD stay rejected on shallow clone.
    fake_sha = _write_plan(shallow, "build", "uncommitted-fake", "# Fake\n")
    _write_track_run(
        shallow,
        "build",
        "uncommitted-fake",
        "01.md",
        f"Plan-SHA: {fake_sha}\nActor: dev\nResult: pass\nCommit: deadbeef1234\n",
    )
    sym_sha = _write_plan(shallow, "build", "sym-head", "# Sym\n")
    _write_track_run(
        shallow,
        "build",
        "sym-head",
        "01.md",
        f"Plan-SHA: {sym_sha}\nActor: dev\nResult: pass\nCommit: HEAD\n",
    )
    after_shallow = {item.item_id: item for item in inspect_tracks(shallow)}
    assert after_shallow["uncommitted-fake"].status == "IN_PROGRESS"
    assert after_shallow["sym-head"].status == "IN_PROGRESS"

    # Squash-merge simulation: ancestor fails, tracked passes only when receipt is clean.
    sq_repo = tmp_path / "squash"
    sq_repo.mkdir()
    _init_git_commit(sq_repo)
    git(sq_repo, "checkout", "-B", "main")
    git(sq_repo, "checkout", "-b", "feat/sq")
    (sq_repo / "work.txt").write_text("work\n", encoding="utf-8")
    git(sq_repo, "add", "work.txt")
    git(sq_repo, "commit", "-m", "feat work")
    orig_sha = git(sq_repo, "rev-parse", "--short=7", "HEAD")
    sq_plan_sha = _write_plan(sq_repo, "build", "sq-item", "# Sq\n")
    _write_track_run(
        sq_repo,
        "build",
        "sq-item",
        "01.md",
        f"Plan-SHA: {sq_plan_sha}\nActor: dev\nResult: pass\nCommit: {orig_sha}\n",
    )
    git(sq_repo, "add", ".")
    git(sq_repo, "commit", "-m", "record sq")
    git(sq_repo, "checkout", "main")
    git(sq_repo, "merge", "--squash", "feat/sq")
    git(sq_repo, "commit", "-m", "feat: squashed merge")

    ancestor_res = {item.item_id: item for item in inspect_tracks(sq_repo)}
    assert ancestor_res["sq-item"].status == "IN_PROGRESS"
    tracked_res = {
        item.item_id: item for item in inspect_tracks(sq_repo, commit_check="tracked")
    }
    assert tracked_res["sq-item"].status == "DONE"

    # Modified receipt fails even under commit_check="tracked".
    run_file = sq_repo / "goat" / "tracks" / "build" / "sq-item" / "runs" / "01.md"
    run_file.write_text(
        run_file.read_text(encoding="utf-8") + "\nExtra note.\n",
        encoding="utf-8",
    )
    dirty_tracked = {
        item.item_id: item for item in inspect_tracks(sq_repo, commit_check="tracked")
    }
    assert dirty_tracked["sq-item"].status == "IN_PROGRESS"

    # Symbolic HEAD remains rejected even when committed cleanly under commit_check="tracked".
    sym_tracked_sha = _write_plan(sq_repo, "build", "sq-head", "# Sq Head\n")
    _write_track_run(
        sq_repo,
        "build",
        "sq-head",
        "01.md",
        f"Plan-SHA: {sym_tracked_sha}\nActor: dev\nResult: pass\nCommit: HEAD\n",
    )
    git(sq_repo, "add", "goat/tracks/build/sq-head")
    git(sq_repo, "commit", "-m", "record symbolic head")
    sym_tracked = {
        item.item_id: item for item in inspect_tracks(sq_repo, commit_check="tracked")
    }
    assert sym_tracked["sq-head"].status == "IN_PROGRESS"


def test_owns_parsing_validation_and_overlap_detection(tmp_path: Path) -> None:
    sha = _init_git_commit(tmp_path)
    _write_plan(tmp_path, "build", "a-foo", "# A\n\nOwns: src/foo, src/shared/*.py\n")
    _write_plan(tmp_path, "build", "b-foobar", "# B\n\nOwns: src/foobar\n")
    _write_plan(
        tmp_path,
        "build",
        "c-serial",
        "# C\n\nDepends-On: a-foo\nOwns: src/foo/sub.py\n",
    )
    done_sha = _write_plan(tmp_path, "build", "d-done", "# D\n\nOwns: src/foo\n")
    _write_track_run(
        tmp_path,
        "build",
        "d-done",
        "01.md",
        f"Plan-SHA: {done_sha}\nActor: dev\nResult: pass\nCommit: {sha}\n",
    )
    _write_plan(tmp_path, "build", "e-bad-rel", "# Bad\n\nOwns: ../outside\n")
    _write_plan(tmp_path, "build", "f-bad-abs", "# Bad\n\nOwns: /etc/passwd\n")
    _write_debug_issue(tmp_path, "g-dbg", "# Dbg\n\nOwns: src/shared/util.py\n")

    reports = inspect_tracks(tmp_path)
    by_id = {item.item_id: item for item in reports}
    assert by_id["a-foo"].owns == ("src/foo", "src/shared/*.py")
    assert by_id["e-bad-rel"].status == "ERROR"
    assert by_id["f-bad-abs"].status == "ERROR"

    overlaps = find_ownership_overlaps(reports)
    assert overlaps == [
        ("build/a-foo", "src/shared/*.py", "debug/g-dbg", "src/shared/util.py")
    ]


def test_owns_doublestar_glob_and_case_colliding_track_ids(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _write_plan(tmp_path, "build", "glob-a", "# A\n\nOwns: src/a/**/*.py\n")
    _write_plan(tmp_path, "build", "glob-b", "# B\n\nOwns: src/a/foo.py\n")
    _write_plan(tmp_path, "build", "glob-c", "# C\n\nOwns: src/b/foo.py\n")

    reports = inspect_tracks(tmp_path)
    overlaps = find_ownership_overlaps(reports)
    assert overlaps == [
        ("build/glob-a", "src/a/**/*.py", "build/glob-b", "src/a/foo.py")
    ]

    lead_root = tmp_path / "lead_glob"
    _write_plan(lead_root, "build", "lead-pat", "# Lead\n\nOwns: **/serve.py\n")
    _write_plan(lead_root, "build", "lead-root-file", "# Root\n\nOwns: serve.py\n")
    _write_plan(lead_root, "build", "lead-nested", "# Nested\n\nOwns: src/harness/serve.py\n")
    _write_plan(lead_root, "build", "lead-other", "# Other\n\nOwns: src/other.py\n")
    lead_overlaps = find_ownership_overlaps(inspect_tracks(lead_root))
    assert ("build/lead-pat", "**/serve.py", "build/lead-root-file", "serve.py") in lead_overlaps
    assert (
        "build/lead-nested",
        "src/harness/serve.py",
        "build/lead-pat",
        "**/serve.py",
    ) in lead_overlaps
    assert all("lead-other" not in pair for pair in lead_overlaps)

    # Simulate case-colliding directory names inside the same track (Linux -> Windows hazard).
    colliding_root = tmp_path / "case_repo"
    build_dir = colliding_root / "goat" / "tracks" / "build"
    debug_dir = colliding_root / "goat" / "tracks" / "debug"
    (build_dir / "Feature-A").mkdir(parents=True)
    (build_dir / "Feature-A" / "plan.md").write_text("# A\n", encoding="utf-8")
    (debug_dir / "Bug-One").mkdir(parents=True)
    (debug_dir / "Bug-One" / "issue.md").write_text("# Bug\n", encoding="utf-8")

    real_iterdir = Path.iterdir
    fake_build_b = build_dir / "feature-a"
    fake_debug_b = debug_dir / "bug-one"
    real_is_dir = Path.is_dir

    def fake_iterdir(self: Path) -> Iterator[Path]:
        items = list(real_iterdir(self))
        if self.resolve() == build_dir.resolve():
            items.append(fake_build_b)
        elif self.resolve() == debug_dir.resolve():
            items.append(fake_debug_b)
        return iter(items)

    def fake_is_dir(self: Path) -> bool:
        if self in (fake_build_b, fake_debug_b):
            return True
        return real_is_dir(self)

    monkeypatch.setattr(Path, "iterdir", fake_iterdir)
    monkeypatch.setattr(Path, "is_dir", fake_is_dir)
    collided = {(item.track, item.item_id): item for item in inspect_tracks(colliding_root)}
    assert collided[("build", "Feature-A")].status == "ERROR"
    assert "Case-colliding track item IDs" in collided[("build", "Feature-A")].detail
    assert collided[("build", "feature-a")].status == "ERROR"
    assert collided[("debug", "Bug-One")].status == "ERROR"
    assert "Case-colliding track item IDs" in collided[("debug", "bug-one")].detail
