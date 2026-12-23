"""Unit and CLI tests for local work-ledger inspection (`vibe doctor --work`)."""

import hashlib
import json
import os
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from vibe.cli import main
from vibe.core import (
    EVIDENCE_DIR,
    STATE_DIR,
    WORK_DIR,
    GitError,
    SafetyError,
    inspect_work_dir,
    write_evidence,
)


def _git_init_and_commit(repo_dir: Path) -> str:
    subprocess.run(["git", "init"], cwd=repo_dir, shell=False, check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"],
        cwd=repo_dir,
        shell=False,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "Test User"],
        cwd=repo_dir,
        shell=False,
        check=True,
        capture_output=True,
    )
    (repo_dir / "README.md").write_text("# Demo\n", encoding="utf-8")
    subprocess.run(
        ["git", "add", "README.md"], cwd=repo_dir, shell=False, check=True, capture_output=True
    )
    subprocess.run(
        ["git", "commit", "-m", "initial"],
        cwd=repo_dir,
        shell=False,
        check=True,
        capture_output=True,
    )
    proc = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"],
        cwd=repo_dir,
        shell=False,
        check=True,
        capture_output=True,
        text=True,
    )
    return proc.stdout.strip()


def _write_plan(
    repo_dir: Path,
    work_id: str,
    body: str = "# Plan\n\n- **Date:** 2026-12-20\n",
) -> tuple[Path, str]:
    plan_path = repo_dir / STATE_DIR / WORK_DIR / work_id / "plan.md"
    plan_path.parent.mkdir(parents=True, exist_ok=True)
    plan_path.write_text(body, encoding="utf-8")
    digest = hashlib.sha256(plan_path.read_bytes()).hexdigest()
    return plan_path, digest


def _write_run(
    plan_path: Path,
    filename: str,
    *,
    plan_sha: str,
    actor: str = "solo",
    result: str = "pass",
    commit: str = "none",
    evidence: str | None = None,
) -> Path:
    run_path = plan_path.parent / "runs" / filename
    run_path.parent.mkdir(parents=True, exist_ok=True)
    content = (
        "# Run\n\n"
        "- **Plan:** ../plan.md\n"
        f"- **Plan-SHA:** {plan_sha}\n"
        "- **Member:** diep\n"
        f"- **Actor:** {actor}\n"
        f"- **Result:** {result}\n"
        f"- **Commit:** {commit}\n"
        "- **Checks:** ruff=0, pyright=0, tach=0, pytest=0\n"
    )
    if evidence is not None:
        content += f"- **Evidence:** {evidence}\n"
    run_path.write_text(content, encoding="utf-8", newline="\n")
    return run_path


def test_doctor_work_absent_dir_returns_zero_skip(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = main(["doctor", "--work", "-C", str(tmp_path)])
    out = capsys.readouterr().out
    assert code == 0
    assert "[SKIP] work:" in out


def test_doctor_work_derives_pending_in_progress_and_done(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    commit_sha = _git_init_and_commit(tmp_path)

    _write_plan(tmp_path, "v0-1/a-pending")

    plan_worker, sha_worker = _write_plan(tmp_path, "v0-1/b-worker")
    _write_run(plan_worker, "2026-12-20_worker.md", plan_sha=sha_worker[:8], actor="worker")

    plan_uncommitted, sha_uncommitted = _write_plan(tmp_path, "v0-1/c-uncommitted")
    _write_run(
        plan_uncommitted,
        "2026-12-20_solo.md",
        plan_sha=sha_uncommitted[:8],
        actor="solo",
        commit="none",
    )

    plan_done8, sha_done8 = _write_plan(tmp_path, "v0-1/d-done-8")
    _write_run(
        plan_done8,
        "2026-12-20_solo.md",
        plan_sha=sha_done8[:8],
        actor="solo",
        commit=commit_sha,
    )

    plan_done64, sha_done64 = _write_plan(tmp_path, "v0-1/e-done-64")
    _write_run(
        plan_done64,
        "2026-12-20_coordinator.md",
        plan_sha=sha_done64,
        actor="coordinator",
        commit=commit_sha,
    )

    code = main(["doctor", "--work", "--json", "-C", str(tmp_path)])
    captured = capsys.readouterr()
    assert code == 0
    assert captured.err == ""
    assert captured.out.isascii()

    payload = json.loads(captured.out.strip())
    assert payload["stage"] == "doctor-work"
    assert payload["status"] == "pass"
    gates = {gate["id"]: gate for gate in payload["gates"]}
    assert gates["v0-1/a-pending"]["status"] == "skip"
    assert "PENDING" in gates["v0-1/a-pending"]["findings"][0]["message"]
    assert gates["v0-1/b-worker"]["status"] == "skip"
    assert "IN_PROGRESS" in gates["v0-1/b-worker"]["findings"][0]["message"]
    assert gates["v0-1/c-uncommitted"]["status"] == "skip"
    assert "IN_PROGRESS" in gates["v0-1/c-uncommitted"]["findings"][0]["message"]
    assert gates["v0-1/d-done-8"]["status"] == "pass"
    assert "DONE" in gates["v0-1/d-done-8"]["findings"][0]["message"]
    assert gates["v0-1/e-done-64"]["status"] == "pass"
    assert "DONE" in gates["v0-1/e-done-64"]["findings"][0]["message"]

    text_code = main(["doctor", "--work", "-C", str(tmp_path)])
    text_out = capsys.readouterr().out
    assert text_code == 0
    assert "[PASS] v0-1/d-done-8: DONE" in text_out
    assert "[PASS] v0-1/e-done-64: DONE" in text_out


def test_doctor_work_flags_status_line_stale_missing_commit_and_bad_header(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _git_init_and_commit(tmp_path)

    _write_plan(
        tmp_path,
        "v0-1/has-status",
        body="# Plan\n\n- **Status:** Done\n",
    )

    plan_stale, sha_stale = _write_plan(tmp_path, "v0-1/stale")
    _write_run(plan_stale, "2026-12-20_solo.md", plan_sha=sha_stale[:8], commit="none")
    plan_stale.write_text("# Plan\n\nModified after run\n", encoding="utf-8")

    plan_missing, sha_missing = _write_plan(tmp_path, "v0-1/missing-commit")
    _write_run(
        plan_missing,
        "2026-12-20_solo.md",
        plan_sha=sha_missing[:8],
        commit="deadbeef",
    )

    plan_bad, _ = _write_plan(tmp_path, "v0-1/bad-run")
    bad_run = plan_bad.parent / "runs" / "2026-12-20_solo.md"
    bad_run.parent.mkdir(parents=True, exist_ok=True)
    bad_run.write_text("# Broken run without header\n", encoding="utf-8")

    code = main(["doctor", "--work", "--json", "-C", str(tmp_path)])
    payload = json.loads(capsys.readouterr().out.strip())
    assert code == 1
    assert payload["status"] == "fail"
    gates = {gate["id"]: gate for gate in payload["gates"]}
    assert gates["v0-1/has-status"]["findings"][0]["rule"] == "plan-has-status"
    assert gates["v0-1/stale"]["findings"][0]["rule"] == "work-stale"
    assert gates["v0-1/missing-commit"]["findings"][0]["rule"] == "work-missing-commit"
    assert gates["v0-1/bad-run"]["findings"][0]["rule"] == "work-invalid-run"


def test_doctor_work_refuses_symlinks_utf16_and_non_git_commit_check(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plan_path, digest = _write_plan(tmp_path, "v0-1/non-git")
    _write_run(plan_path, "2026-12-20_solo.md", plan_sha=digest[:8], commit="abc1234")
    with pytest.raises(GitError):
        inspect_work_dir(tmp_path)

    utf16_repo = tmp_path / "utf16"
    bad_plan, _ = _write_plan(utf16_repo, "v0-1/bad-enc")
    bad_plan.write_bytes(b"\xff\xfe" + "# Plan\n".encode("utf-16-le"))
    with pytest.raises(SafetyError):
        inspect_work_dir(utf16_repo)

    link_repo = tmp_path / "link"
    _write_plan(link_repo, "v0-1/sym")
    real_is_symlink = Path.is_symlink

    def fake_plan_symlink(self: Path) -> bool:
        if self.name == "plan.md":
            return True
        return real_is_symlink(self)

    monkeypatch.setattr(Path, "is_symlink", fake_plan_symlink)
    with pytest.raises(SafetyError):
        inspect_work_dir(link_repo)


def test_doctor_work_ignores_status_inside_fences_and_html_comments(tmp_path: Path) -> None:
    _git_init_and_commit(tmp_path)
    _write_plan(
        tmp_path,
        "v0-1/safe-examples",
        body=(
            "# Plan\n\n"
            "~~~md\n"
            "- **Status:** Ignored in tilde fence\n"
            "~~~\n\n"
            "- Example:\n\n"
            "    ```md\n"
            "    - **Status:** Ignored in list fence\n"
            "    ```\n\n"
            "<!--\n"
            "- **Status:** Ignored in html comment\n"
            "-->\n"
        ),
    )

    reports = inspect_work_dir(tmp_path)
    assert len(reports) == 1
    assert reports[0].status == "PENDING"
    assert reports[0].issues == ()


@pytest.mark.parametrize(
    "prefix",
    [
        "Inline `<!--` here\n",
        "<!-->\n",
        "<!--->\n",
        "<!--\n```sh\necho hi\n-->\n",
    ],
)
def test_doctor_work_still_catches_status_after_edge_comments(
    tmp_path: Path,
    prefix: str,
) -> None:
    _git_init_and_commit(tmp_path)
    _write_plan(
        tmp_path,
        "v0-1/exposed-status",
        body=f"# Plan\n\n{prefix}- **Status:** Active\n",
    )

    reports = inspect_work_dir(tmp_path)
    assert len(reports) == 1
    assert any(issue[0] == "plan-has-status" for issue in reports[0].issues)


def test_doctor_work_requires_evidence_on_build_track_and_validates_lifecycle(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    commit1 = _git_init_and_commit(tmp_path)

    # Legacy run outside build/ without Evidence remains DONE
    legacy_plan, legacy_sha = _write_plan(tmp_path, "v0-1/legacy-ok")
    _write_run(legacy_plan, "2026-12-22_solo.md", plan_sha=legacy_sha[:8], commit=commit1)

    # build/ run missing Evidence fails with evidence-missing (Decision 1B)
    missing_plan, missing_sha = _write_plan(tmp_path, "build/v0-1-1/no-evidence")
    _write_run(missing_plan, "2026-12-22_solo.md", plan_sha=missing_sha[:8], commit=commit1)

    code_missing = main(["doctor", "--work", "--json", "-C", str(tmp_path)])
    payload_missing = json.loads(capsys.readouterr().out.strip())
    assert code_missing == 1
    gates_missing = {g["id"]: g for g in payload_missing["gates"]}
    assert gates_missing["v0-1/legacy-ok"]["status"] == "pass"
    assert gates_missing["build/v0-1-1/no-evidence"]["status"] == "fail"
    assert (
        gates_missing["build/v0-1-1/no-evidence"]["findings"][0]["rule"] == "evidence-missing"
    )

    # Remove no-evidence item and test valid [red, green] evidence across subsequent commits
    (missing_plan.parent / "runs" / "2026-12-22_solo.md").unlink()
    missing_plan.unlink()

    build_plan, build_sha = _write_plan(tmp_path, "build/v0-1-1/slice-1")
    red_rec = write_evidence(
        tmp_path,
        build_plan.parent,
        kind="red",
        stage="fast",
        gate=None,
        recorded_exit_code=1,
        raw_log_text="[FAIL] doc-check\nSUMMARY: FAIL\n",
    )

    # Change code, record green evidence, commit, then make an unrelated later commit
    (tmp_path / "feature.py").write_text("x = 1\n", encoding="utf-8", newline="\n")
    green_rec = write_evidence(
        tmp_path,
        build_plan.parent,
        kind="green",
        stage="full",
        gate=None,
        recorded_exit_code=0,
        raw_log_text="[PASS] doc-check\nSUMMARY: PASS\n",
    )
    run_file = _write_run(
        build_plan,
        "2026-12-22_solo.md",
        plan_sha=build_sha[:8],
        commit="none",
        evidence=f"{red_rec.id}, {green_rec.id}",
    )

    # Uncommitted with fresh green evidence -> IN_PROGRESS, exit 0
    assert main(["doctor", "--work", "-C", str(tmp_path)]) == 0
    capsys.readouterr()

    # Commit feature.py, update Commit in run summary, then make an unrelated follow-up commit
    subprocess.run(
        ["git", "add", "feature.py"],
        cwd=tmp_path,
        shell=False,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "commit", "-m", "feat: add feature"],
        cwd=tmp_path,
        shell=False,
        check=True,
        capture_output=True,
    )
    feat_sha = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"],
        cwd=tmp_path,
        shell=False,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    _write_run(
        build_plan,
        "2026-12-22_solo.md",
        plan_sha=build_sha[:8],
        commit=feat_sha,
        evidence=f"{red_rec.id}, {green_rec.id}",
    )

    (tmp_path / "later.txt").write_text("later commit\n", encoding="utf-8", newline="\n")
    subprocess.run(
        ["git", "add", "later.txt"],
        cwd=tmp_path,
        shell=False,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "commit", "-m", "chore: unrelated later commit"],
        cwd=tmp_path,
        shell=False,
        check=True,
        capture_output=True,
    )

    # Historical DONE remains valid against feat_sha tree despite later commits
    code_done = main(["doctor", "--work", "--json", "-C", str(tmp_path)])
    payload_done = json.loads(capsys.readouterr().out.strip())
    assert code_done == 0
    gates_done = {g["id"]: g for g in payload_done["gates"]}
    assert gates_done["build/v0-1-1/slice-1"]["status"] == "pass"
    assert "DONE" in gates_done["build/v0-1-1/slice-1"]["findings"][0]["message"]

    # Reference ONLY red evidence -> evidence-failed (exit 1)
    _write_run(
        build_plan,
        "2026-12-22_solo.md",
        plan_sha=build_sha[:8],
        commit=feat_sha,
        evidence=red_rec.id,
    )
    assert main(["doctor", "--work", "--json", "-C", str(tmp_path)]) == 1
    red_only = {g["id"]: g for g in json.loads(capsys.readouterr().out.strip())["gates"]}
    assert red_only["build/v0-1-1/slice-1"]["findings"][0]["rule"] == "evidence-failed"

    # Reference diagnostic fail evidence alongside green -> evidence-failed (exit 1)
    diag_fail = write_evidence(
        tmp_path,
        build_plan.parent,
        kind="fail",
        stage="fast",
        gate=None,
        recorded_exit_code=1,
        raw_log_text="[FAIL] doc-check\nSUMMARY: FAIL\n",
    )
    _write_run(
        build_plan,
        "2026-12-22_solo.md",
        plan_sha=build_sha[:8],
        commit=feat_sha,
        evidence=f"{diag_fail.id}, {green_rec.id}",
    )
    assert main(["doctor", "--work", "--json", "-C", str(tmp_path)]) == 1
    with_fail = {g["id"]: g for g in json.loads(capsys.readouterr().out.strip())["gates"]}
    assert with_fail["build/v0-1-1/slice-1"]["findings"][0]["rule"] == "evidence-failed"

    # Tamper with green log -> evidence-tampered (exit 1)
    _write_run(
        build_plan,
        "2026-12-22_solo.md",
        plan_sha=build_sha[:8],
        commit=feat_sha,
        evidence=green_rec.id,
    )
    (build_plan.parent / EVIDENCE_DIR / green_rec.log_file).write_text(
        "tampered\n",
        encoding="utf-8",
        newline="\n",
    )
    assert main(["doctor", "--work", "--json", "-C", str(tmp_path)]) == 1
    tampered = {g["id"]: g for g in json.loads(capsys.readouterr().out.strip())["gates"]}
    assert tampered["build/v0-1-1/slice-1"]["findings"][0]["rule"] == "evidence-tampered"

    # Uncommitted edit after recording -> evidence-stale / STALE (exit 1)
    assert run_file.is_file()
    fresh_rec = write_evidence(
        tmp_path,
        build_plan.parent,
        kind="green",
        stage="full",
        gate=None,
        recorded_exit_code=0,
        raw_log_text="[PASS] doc-check\nSUMMARY: PASS\n",
    )
    _write_run(
        build_plan,
        "2026-12-22_solo.md",
        plan_sha=build_sha[:8],
        commit="none",
        evidence=fresh_rec.id,
    )
    (tmp_path / "feature.py").write_text("x = 2\n", encoding="utf-8", newline="\n")
    assert main(["doctor", "--work", "--json", "-C", str(tmp_path)]) == 1
    stale = {g["id"]: g for g in json.loads(capsys.readouterr().out.strip())["gates"]}
    assert stale["build/v0-1-1/slice-1"]["findings"][0]["rule"] == "evidence-stale"
    assert "STALE" in stale["build/v0-1-1/slice-1"]["findings"][0]["message"]

    # Corrupt evidence JSON -> doctor --work fails closed with exit 2
    (build_plan.parent / EVIDENCE_DIR / f"{fresh_rec.id}.json").write_text(
        "{not valid json",
        encoding="utf-8",
        newline="\n",
    )
    assert main(["doctor", "--work", "-C", str(tmp_path)]) == 2
    assert "[ERR]" in capsys.readouterr().err


_TSV_HEADER = "id\tseverity\tsource\tlocation\tsummary\tdecision\treason\tevidence\tcommit"


def _write_findings(repo_dir: Path, slug: str, rows: list[str]) -> Path:
    tsv_path = repo_dir / STATE_DIR / WORK_DIR / "debug" / slug / "findings.tsv"
    tsv_path.parent.mkdir(parents=True, exist_ok=True)
    body = "\n".join([_TSV_HEADER, *rows]) + "\n"
    tsv_path.write_bytes(body.encode("utf-8"))
    return tsv_path


def test_doctor_work_multi_track_build_debug_and_legacy(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    commit_sha = _git_init_and_commit(tmp_path)

    # Legacy item
    legacy_plan, legacy_sha = _write_plan(tmp_path, "v0-1/legacy-item")
    _write_run(legacy_plan, "2026-12-23_solo.md", plan_sha=legacy_sha[:8], commit=commit_sha)

    # Build item with valid green evidence
    build_plan, build_sha = _write_plan(tmp_path, "build/v0-1-1/slice-x")
    build_green = write_evidence(
        tmp_path,
        build_plan.parent,
        kind="green",
        stage="full",
        gate=None,
        recorded_exit_code=0,
        raw_log_text="[PASS] doc-check\nSUMMARY: PASS\n",
    )
    _write_run(
        build_plan,
        "2026-12-23_solo.md",
        plan_sha=build_sha[:8],
        commit=commit_sha,
        evidence=build_green.id,
    )

    # Empty debug directory -> PENDING
    empty_debug = tmp_path / STATE_DIR / WORK_DIR / "debug" / "2026-12-23-empty"
    empty_debug.mkdir(parents=True, exist_ok=True)

    # Resolved debug item -> DONE (pass)
    done_debug = tmp_path / STATE_DIR / WORK_DIR / "debug" / "2026-12-23-done"
    done_debug.mkdir(parents=True, exist_ok=True)
    done_green = write_evidence(
        tmp_path,
        done_debug,
        kind="green",
        stage="full",
        gate=None,
        recorded_exit_code=0,
        raw_log_text="[PASS] doc-check\nSUMMARY: PASS\n",
    )
    _write_findings(
        tmp_path,
        "2026-12-23-done",
        [
            f"F1\tHIGH\treview\tREADME.md:1\tfixed bug\tfixed\t\t{done_green.id}\t{commit_sha}",
            "F2\tLOW\treview\tREADME.md:2\tminor\tdeferred\t'-wontfix\t\t",
        ],
    )

    # Debug item with open LOW only -> non-blocking SKIP (exit 0)
    low_debug = tmp_path / STATE_DIR / WORK_DIR / "debug" / "2026-12-23-low"
    low_debug.mkdir(parents=True, exist_ok=True)
    _write_findings(
        tmp_path,
        "2026-12-23-low",
        ["L1\tLOW\taudit\tREADME.md:3\tpolish\topen\t\t\t"],
    )

    # Non-directory file inside debug/ is ignored cleanly
    (tmp_path / STATE_DIR / WORK_DIR / "debug" / "notes.txt").write_text(
        "ignore\n",
        encoding="utf-8",
    )

    json_code = main(["doctor", "--work", "--json", "-C", str(tmp_path)])
    payload = json.loads(capsys.readouterr().out.strip())
    assert json_code == 0
    assert payload["status"] == "pass"
    gates = {g["id"]: g for g in payload["gates"]}
    assert list(gates.keys()) == sorted(gates.keys())
    assert gates["v0-1/legacy-item"]["status"] == "pass"
    assert gates["build/v0-1-1/slice-x"]["status"] == "pass"
    assert gates["debug/2026-12-23-empty"]["status"] == "skip"
    assert "PENDING (no findings.tsv)" in gates["debug/2026-12-23-empty"]["findings"][0]["message"]
    assert gates["debug/2026-12-23-done"]["status"] == "pass"
    assert "DONE (findings=2, fixed=1, deferred=1" in (
        gates["debug/2026-12-23-done"]["findings"][0]["message"]
    )
    assert gates["debug/2026-12-23-low"]["status"] == "skip"
    low_rules = [f["rule"] for f in gates["debug/2026-12-23-low"]["findings"]]
    assert low_rules == ["work-done", "triage-open-low"]

    text_code = main(["doctor", "--work", "-C", str(tmp_path)])
    text_out = capsys.readouterr().out
    assert text_code == 0
    assert "[PASS] debug/2026-12-23-done: DONE" in text_out
    assert "[SKIP] debug/2026-12-23-low: DONE" in text_out
    assert "[SKIP] debug/2026-12-23-empty: PENDING (no findings.tsv)" in text_out


def test_doctor_work_flags_debug_triage_violations(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _git_init_and_commit(tmp_path)

    _write_findings(
        tmp_path,
        "2026-12-23-open",
        ["H1\tHIGH\taudit\ta.py:1\topen high\topen\t\t\t"],
    )
    _write_findings(
        tmp_path,
        "2026-12-23-no-ev",
        ["H2\tHIGH\taudit\ta.py:2\tno evidence\tfixed\t\t\t"],
    )
    _write_findings(
        tmp_path,
        "2026-12-23-no-reason",
        ["M1\tMEDIUM\taudit\ta.py:3\tno reason\tdeferred\t\t\t"],
    )
    _write_findings(
        tmp_path,
        "2026-12-23-invalid",
        ["F1\tHIGH\taudit\ta.py:4\t=SUM(A1)\topen\t\t\t"],
    )

    code = main(["doctor", "--work", "--json", "-C", str(tmp_path)])
    payload = json.loads(capsys.readouterr().out.strip())
    assert code == 1
    assert payload["status"] == "fail"
    gates = {g["id"]: g for g in payload["gates"]}
    assert gates["debug/2026-12-23-open"]["findings"][0]["rule"] == "triage-open"
    assert gates["debug/2026-12-23-no-ev"]["findings"][0]["rule"] == "triage-missing-evidence"
    assert gates["debug/2026-12-23-no-reason"]["findings"][0]["rule"] == "triage-missing-reason"
    assert gates["debug/2026-12-23-invalid"]["findings"][0]["rule"] == "triage-invalid"


@pytest.mark.parametrize(
    ("target_name", "rel_path"),
    [
        ("plan.md", "v0-1/hardlink-plan/plan.md"),
        ("2026-12-23_solo.md", "v0-1/hardlink-run/runs/2026-12-23_solo.md"),
        ("findings.tsv", "debug/2026-12-23-hardlink/findings.tsv"),
    ],
)
def test_doctor_work_refuses_hardlinks_on_ledger_files(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    target_name: str,
    rel_path: str,
) -> None:
    if target_name == "findings.tsv":
        _write_findings(tmp_path, "2026-12-23-hardlink", [])
    elif target_name == "plan.md":
        _write_plan(tmp_path, "v0-1/hardlink-plan")
    else:
        plan_path, digest = _write_plan(tmp_path, "v0-1/hardlink-run")
        _write_run(plan_path, "2026-12-23_solo.md", plan_sha=digest[:8])

    assert (tmp_path / STATE_DIR / WORK_DIR / rel_path).is_file()
    real_lstat = os.lstat

    def fake_lstat(path: str | os.PathLike[str]) -> object:
        res = real_lstat(path)
        if Path(path).name == target_name:
            return SimpleNamespace(st_reparse_tag=0, st_nlink=2)
        return res

    monkeypatch.setattr(os, "lstat", fake_lstat)
    with pytest.raises(SafetyError, match="Hardlink refused"):
        inspect_work_dir(tmp_path)


@pytest.mark.parametrize("bad_kind", ["debug-file", "build-file", "findings-dir"])
def test_doctor_work_rejects_invalid_track_entry_types_with_exit_2(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    bad_kind: str,
) -> None:
    work_root = tmp_path / STATE_DIR / WORK_DIR
    work_root.mkdir(parents=True, exist_ok=True)
    if bad_kind == "debug-file":
        (work_root / "debug").write_text("not a dir\n", encoding="utf-8")
    elif bad_kind == "build-file":
        (work_root / "build").write_text("not a dir\n", encoding="utf-8")
    else:
        (work_root / "debug" / "2026-12-23-bad" / "findings.tsv").mkdir(parents=True)

    code = main(["doctor", "--work", "-C", str(tmp_path)])
    err = capsys.readouterr().err
    assert code == 2
    assert "[ERR]" in err


def test_doctor_work_windows_mixed_case_tracks_and_stale_debug(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    commit_sha = _git_init_and_commit(tmp_path)
    monkeypatch.setattr(os, "name", "nt")

    build_plan, build_sha = _write_plan(tmp_path, "Build/v0-1-1/slice-case")
    _write_run(build_plan, "2026-12-23_solo.md", plan_sha=build_sha[:8], commit=commit_sha)

    debug_dir = tmp_path / STATE_DIR / WORK_DIR / "DEBUG" / "2026-12-23-case"
    debug_dir.mkdir(parents=True, exist_ok=True)
    green_rec = write_evidence(
        tmp_path,
        debug_dir,
        kind="green",
        stage="full",
        gate=None,
        recorded_exit_code=0,
        raw_log_text="[PASS] doc-check\nSUMMARY: PASS\n",
    )
    (tmp_path / "README.md").write_text("# Changed\n", encoding="utf-8", newline="\n")
    tsv_path = debug_dir / "findings.tsv"
    tsv_path.write_bytes(
        (
            f"{_TSV_HEADER}\n"
            f"F1\tHIGH\taudit\tREADME.md:1\tstale fix\tfixed\t\t{green_rec.id}\tpending\n"
        ).encode()
    )

    code = main(["doctor", "--work", "--json", "-C", str(tmp_path)])
    payload = json.loads(capsys.readouterr().out.strip())
    assert code == 1
    gates = {g["id"]: g for g in payload["gates"]}
    assert gates["Build/v0-1-1/slice-case"]["findings"][0]["rule"] == "evidence-missing"
    stale_gate = gates["DEBUG/2026-12-23-case"]
    assert stale_gate["findings"][0]["rule"] == "evidence-stale"
    assert "STALE |" in stale_gate["findings"][0]["message"]


def test_doctor_work_refuses_git_dir_and_dangling_runs_symlink(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    git_entry = tmp_path / STATE_DIR / WORK_DIR / "debug" / ".git"
    git_entry.mkdir(parents=True, exist_ok=True)
    with pytest.raises(SafetyError, match=r"\.git"):
        inspect_work_dir(tmp_path)

    repo2 = tmp_path / "dangling"
    _write_plan(repo2, "v0-1/sym-runs")
    real_is_symlink = Path.is_symlink

    def fake_runs_symlink(self: Path) -> bool:
        if self.name == "runs":
            return True
        return real_is_symlink(self)

    monkeypatch.setattr(Path, "is_symlink", fake_runs_symlink)
    with pytest.raises(SafetyError, match="Symlink or junction refused"):
        inspect_work_dir(repo2)


def test_doctor_work_dag_ready_blocked_and_mermaid_and_legacy_pending(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    commit_sha = _git_init_and_commit(tmp_path)

    # Standalone legacy plan stays PENDING
    _write_plan(tmp_path, "v0-1/standalone")

    # S1 is DONE (with valid green evidence)
    s1_plan, s1_sha = _write_plan(
        tmp_path,
        "build/v0-2/s1",
        body=(
            "# S1\n\n"
            "- **Depends-On:** none\n"
            "- **Owns:** src/a.py\n"
        ),
    )
    s1_green = write_evidence(
        tmp_path,
        s1_plan.parent,
        kind="green",
        stage="full",
        gate=None,
        recorded_exit_code=0,
        raw_log_text="SUMMARY: PASS\n",
    )
    _write_run(
        s1_plan,
        "2026-12-23_solo.md",
        plan_sha=s1_sha[:8],
        commit=commit_sha,
        evidence=s1_green.id,
    )

    # S2 and S3 depend on DONE S1 with disjoint Owns -> READY
    _write_plan(
        tmp_path,
        "build/v0-2/s2",
        body=(
            "# S2\n\n"
            "- **Depends-On:** build/v0-2/s1\n"
            "- **Owns:** src/b.py\n"
            "```\n"
            "- **Depends-On:** fake/in-fence\n"
            "```\n"
            "<!--\n"
            "- **Owns:** ../evil\n"
            "-->\n"
        ),
    )
    _write_plan(
        tmp_path,
        "build/v0-2/s3",
        body=(
            "# S3\n\n"
            "- **Depends-On:** build/v0-2/s1\n"
            "- **Owns:** src/c.py\n"
        ),
    )

    # S4 depends on S2 and S3 -> BLOCKED
    _write_plan(
        tmp_path,
        "build/v0-2/s4",
        body=(
            "# S4\n\n"
            "- **Depends-On:** build/v0-2/s2, build/v0-2/s3\n"
            "- **Owns:** src/d.py\n"
        ),
    )

    code = main(["doctor", "--work", "--json", "-C", str(tmp_path)])
    payload = json.loads(capsys.readouterr().out.strip())
    assert code == 0
    gates = {g["id"]: g for g in payload["gates"]}
    assert gates["v0-1/standalone"]["findings"][0]["rule"] == "work-pending"
    assert gates["build/v0-2/s1"]["status"] == "pass"
    assert gates["build/v0-2/s2"]["findings"][0]["rule"] == "work-ready"
    assert gates["build/v0-2/s3"]["findings"][0]["rule"] == "work-ready"
    assert gates["build/v0-2/s4"]["findings"][0]["rule"] == "work-blocked"
    assert "waiting=" in gates["build/v0-2/s4"]["findings"][0]["message"]

    mermaid_code = main(["doctor", "--work", "--mermaid", "-C", str(tmp_path)])
    mermaid_out = capsys.readouterr()
    assert mermaid_code == 0
    assert mermaid_out.err == ""
    assert mermaid_out.out.isascii()
    assert mermaid_out.out.startswith("flowchart LR\n")
    assert "build/v0-2/s2 (READY)" in mermaid_out.out
    assert "build/v0-2/s4 (BLOCKED)" in mermaid_out.out
    assert "-->" in mermaid_out.out


def test_doctor_work_dag_overlap_exit_1_and_mermaid_preserves_exit_code(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _git_init_and_commit(tmp_path)
    _write_plan(
        tmp_path,
        "build/v0-2/a",
        body="# A\n\n- **Owns:** src/shared/*.py\n",
    )
    _write_plan(
        tmp_path,
        "build/v0-2/b",
        body="# B\n\n- **Owns:** src/shared/util.py\n",
    )

    code = main(["doctor", "--work", "--json", "-C", str(tmp_path)])
    payload = json.loads(capsys.readouterr().out.strip())
    assert code == 1
    gates = {g["id"]: g for g in payload["gates"]}
    assert gates["build/v0-2/a"]["findings"][0]["rule"] == "work-owns-overlap"
    assert gates["build/v0-2/b"]["findings"][0]["rule"] == "work-owns-overlap"

    mermaid_code = main(["doctor", "--work", "--mermaid", "-C", str(tmp_path)])
    captured = capsys.readouterr()
    assert mermaid_code == 1
    assert captured.out.startswith("flowchart LR\n")
    assert "overlaps with" in captured.err
    assert "src/shared/*.py" in captured.err
    assert "src/shared/util.py" in captured.err


@pytest.mark.parametrize(
    ("plans", "expected_err"),
    [
        (
            [
                ("build/v0-2/a", "# A\n\n- **Depends-On:** build/v0-2/b\n"),
                ("build/v0-2/b", "# B\n\n- **Depends-On:** build/v0-2/a\n"),
            ],
            "work-dag-cycle",
        ),
        (
            [("build/v0-2/a", "# A\n\n- **Depends-On:** build/v0-2/missing\n")],
            "work-dag-unknown-dep",
        ),
        (
            [("build/v0-2/a", "# A\n\n- **Owns:** ../escape.py\n")],
            "work-owns-invalid",
        ),
        (
            [("build/v0-2/a", "# A\n\n- **Owns:** src/a.py\x0c../evil\n")],
            "work-owns-invalid",
        ),
        (
            [("build/v0-2/a", "# A\n\n- **Owns:** src/\n")],
            "work-owns-invalid",
        ),
    ],
)
def test_doctor_work_dag_errors_exit_2(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    plans: list[tuple[str, str]],
    expected_err: str,
) -> None:
    _git_init_and_commit(tmp_path)
    for work_id, body in plans:
        _write_plan(tmp_path, work_id, body=body)

    code = main(["doctor", "--work", "-C", str(tmp_path)])
    err = capsys.readouterr().err
    assert code == 2
    assert expected_err in err

    mermaid_code = main(["doctor", "--work", "--mermaid", "-C", str(tmp_path)])
    mermaid_cap = capsys.readouterr()
    assert mermaid_code == 2
    assert mermaid_cap.out == ""
    assert expected_err in mermaid_cap.err


def test_doctor_mermaid_flag_usage_errors_exit_2(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["doctor", "--mermaid", "-C", str(tmp_path)]) == 2
    assert "--mermaid requires --work" in capsys.readouterr().err

    assert main(["doctor", "--work", "--mermaid", "--json", "-C", str(tmp_path)]) == 2
    payload = json.loads(capsys.readouterr().out.strip())
    assert payload["exit_code"] == 2
    assert "--mermaid cannot be combined with --json" in payload["gates"][0]["findings"][0][
        "message"
    ]
