"""Unit tests for vibe.core.work append-only vibe/works/{build,debug}/ inspection."""

import hashlib
import subprocess
from pathlib import Path

import pytest

from vibe.core import SafetyError, inspect_works, run_git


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


def _write_build_plan(repo_root: Path, work_id: str, content: str) -> str:
    path = repo_root / "vibe" / "works" / "build" / work_id / "plan.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = content.encode("utf-8")
    path.write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()[:8]


def _write_run(repo_root: Path, work_id: str, filename: str, content: str) -> None:
    path = repo_root / "vibe" / "works" / "build" / work_id / "runs" / filename
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _write_debug_issue(repo_root: Path, work_id: str, content: str) -> None:
    path = repo_root / "vibe" / "works" / "debug" / work_id / "issue.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _write_debug_note(repo_root: Path, work_id: str, filename: str, content: str) -> None:
    path = repo_root / "vibe" / "works" / "debug" / work_id / "notes" / filename
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def test_inspect_works_empty_when_absent(tmp_path: Path) -> None:
    assert inspect_works(tmp_path) == []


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

    by_id = {item.work_id: item for item in inspect_works(tmp_path)}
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
    (tmp_path / "vibe" / "works" / "build" / "no-plan").mkdir(parents=True)

    by_id = {item.work_id: item for item in inspect_works(tmp_path)}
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
    _write_debug_note(
        tmp_path,
        "02-inv",
        "20261224-1100_dev_1111.md",
        "Actor: dev\nType: repro\nCommit: -\n",
    )

    _write_debug_issue(tmp_path, "03-done", "# Done\n\n## Symptom\nFixed.\n")
    _write_debug_note(
        tmp_path,
        "03-done",
        "20261224-1105_dev_2222.md",
        f"Actor: dev\nType: verified\nCommit: {sha}\n",
    )

    _write_debug_issue(tmp_path, "04-wontfix", "# Wontfix\n\n## Symptom\nExpected.\n")
    _write_debug_note(
        tmp_path,
        "04-wontfix",
        "20261224-1110_dev_3333.md",
        "Actor: dev\nType: wontfix\nCommit: -\n",
    )

    _write_debug_issue(tmp_path, "05-bad-commit", "# Bad\n\n## Symptom\nMissing sha.\n")
    _write_debug_note(
        tmp_path,
        "05-bad-commit",
        "20261224-1115_dev_4444.md",
        "Actor: dev\nType: verified\nCommit: badsha9999\n",
    )

    _write_debug_issue(tmp_path, "06-bad-type", "# Bad type\n")
    _write_debug_note(
        tmp_path,
        "06-bad-type",
        "20261224-1120_dev_5555.md",
        "Actor: dev\nType: magic\n",
    )

    _write_debug_issue(tmp_path, "07-status", "Status: OPEN\n# Bad\n")
    (tmp_path / "vibe" / "works" / "debug" / "08-missing").mkdir(parents=True)

    by_id = {item.work_id: item for item in inspect_works(tmp_path)}
    assert by_id["01-open"].status == "OPEN"
    assert by_id["02-inv"].status == "INVESTIGATING"
    assert by_id["03-done"].status == "DONE"
    assert by_id["04-wontfix"].status == "DONE"
    assert by_id["05-bad-commit"].status == "INVESTIGATING"
    assert by_id["06-bad-type"].status == "ERROR"
    assert by_id["07-status"].status == "ERROR"
    assert by_id["08-missing"].status == "ERROR"


def test_inspect_works_refuses_non_dir_works_root(tmp_path: Path) -> None:
    vibe_dir = tmp_path / "vibe"
    vibe_dir.mkdir()
    (vibe_dir / "works").write_text("not a dir\n", encoding="utf-8")
    with pytest.raises(SafetyError, match="not a directory"):
        inspect_works(tmp_path)
