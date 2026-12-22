"""Unit and CLI tests for local work-ledger inspection (`vibe doctor --work`)."""

import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from vibe.cli import main
from vibe.core import STATE_DIR, WORK_DIR, GitError, SafetyError, inspect_work_dir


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
    run_path.write_text(content, encoding="utf-8")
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
