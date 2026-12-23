"""Unit tests for findings.tsv parsing and debug-track triage validation."""

import codecs
import os
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from vibe.core import (
    EVIDENCE_DIR,
    ConfigError,
    EvidenceRecord,
    GitError,
    SafetyError,
    compute_commit_content_sha256,
    compute_workspace_content_sha256,
    is_git_repo,
    write_evidence,
)
from vibe.core.triage import (
    FINDINGS_FILENAME,
    FINDINGS_HEADER,
    DebugTriageResult,
    parse_findings_tsv,
    validate_debug_triage,
)


def _git(repo_dir: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=repo_dir,
        shell=False,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def _init_repo(repo_dir: Path) -> str:
    _git(repo_dir, "init")
    _git(repo_dir, "config", "user.email", "test@example.com")
    _git(repo_dir, "config", "user.name", "Test User")
    (repo_dir / "app.py").write_text("VALUE = 1\n", encoding="utf-8", newline="\n")
    _git(repo_dir, "add", "-A")
    _git(repo_dir, "commit", "-m", "chore: initial baseline")
    return _git(repo_dir, "rev-parse", "HEAD").stdout.strip()


def _make_debug_dir(repo_dir: Path, slug: str = "2026-12-23-audit") -> Path:
    debug_dir = repo_dir / ".vibe" / "work" / "debug" / slug
    debug_dir.mkdir(parents=True, exist_ok=True)
    return debug_dir


def _tsv(rows: list[tuple[str, ...]]) -> str:
    lines = ["\t".join(FINDINGS_HEADER), *("\t".join(row) for row in rows)]
    return "\n".join(lines) + "\n"


def _write_tsv(debug_dir: Path, content: str) -> Path:
    tsv_path = debug_dir / FINDINGS_FILENAME
    tsv_path.write_bytes(content.encode("utf-8"))
    return tsv_path


def _record(
    repo_dir: Path,
    debug_dir: Path,
    *,
    kind: str,
    exit_code: int,
) -> EvidenceRecord:
    ev_kind = "green" if kind == "green" else ("red" if kind == "red" else "fail")
    return write_evidence(
        repo_dir,
        debug_dir,
        kind=ev_kind,
        stage="fast",
        gate=None,
        recorded_exit_code=exit_code,
        raw_log_text=f"kind={kind}\n",
    )


def _validate(repo_dir: Path, debug_dir: Path) -> DebugTriageResult:
    def _require_git() -> None:
        if not is_git_repo(repo_dir):
            raise GitError("Not a git repository.")

    return validate_debug_triage(
        repo_dir,
        debug_dir,
        get_workspace_sha=lambda: compute_workspace_content_sha256(repo_dir),
        get_commit_sha=lambda ref: compute_commit_content_sha256(repo_dir, ref),
        require_git_repo=_require_git,
    )


def test_good_fixed_red_green_deferred_and_open_low_and_header_only(tmp_path: Path) -> None:
    _init_repo(tmp_path)
    debug_dir = _make_debug_dir(tmp_path)

    # Header-only yields PENDING
    _write_tsv(debug_dir, _tsv([]))
    pending = _validate(tmp_path, debug_dir)
    assert pending.status == "PENDING"
    assert pending.issues == ()
    assert pending.notes == ()
    assert pending.summary == "findings=0, fixed=0, deferred=0, rejected=0, open_low=0"

    # HIGH fixed (red, green) + LOW deferred with escaped formula prefix + LOW open note
    red_rec = _record(tmp_path, debug_dir, kind="red", exit_code=1)
    green_rec = _record(tmp_path, debug_dir, kind="green", exit_code=0)
    _write_tsv(
        debug_dir,
        _tsv([
            (
                "F1",
                "HIGH",
                "audit",
                "app.py:1",
                "Crash on empty input",
                "fixed",
                "Added guard",
                f"{red_rec.id}, {green_rec.id}",
                "pending",
            ),
            (
                "F2",
                "LOW",
                "review",
                "app.py:2",
                "Minor naming nit",
                "deferred",
                "'-wontfix",
                "-",
                "-",
            ),
            (
                "F3",
                "LOW",
                "review",
                "app.py:3",
                "Optional cleanup",
                "open",
                "",
                "none",
                "",
            ),
        ]),
    )
    done = _validate(tmp_path, debug_dir)
    assert done.status == "DONE"
    assert done.issues == ()
    assert len(done.notes) == 1
    assert done.notes[0][0] == "triage-open-low"
    assert done.summary == "findings=3, fixed=1, deferred=1, rejected=0, open_low=1"


def test_good_committed_fixed_survives_later_unrelated_commit(tmp_path: Path) -> None:
    head = _init_repo(tmp_path)
    debug_dir = _make_debug_dir(tmp_path)
    green_rec = _record(tmp_path, debug_dir, kind="green", exit_code=0)

    # Create a later unrelated commit; committed SHA evidence must still validate as DONE
    (tmp_path / "other.txt").write_text("later change\n", encoding="utf-8", newline="\n")
    _git(tmp_path, "add", "other.txt")
    _git(tmp_path, "commit", "-m", "chore: unrelated follow-up")

    _write_tsv(
        debug_dir,
        _tsv([
            (
                "F1",
                "HIGH",
                "audit",
                "app.py:1",
                "Fixed bug",
                "fixed",
                "Verified at commit",
                green_rec.id,
                head,
            ),
        ]),
    )
    res = _validate(tmp_path, debug_dir)
    assert res.status == "DONE"
    assert res.issues == ()
    assert res.summary == "findings=1, fixed=1, deferred=0, rejected=0, open_low=0"


@pytest.mark.parametrize(
    "content",
    [
        "",
        "\n",
        "id\tseverity\twrong\tlocation\tsummary\tdecision\treason\tevidence\tcommit\n",
        "\t".join(FINDINGS_HEADER) + "\r\n",
        "\ufeff" + _tsv([]),
        _tsv([("F1", "HIGH", "audit")]),
        _tsv([("F1", "HIGH", "a", "b", "c", "open", "d", "e", "f", "extra")]),
        _tsv([]) + "\n",
        "\t".join(FINDINGS_HEADER) + "\r" + "\n",
        "\t".join(FINDINGS_HEADER) + "\r" + "x",
        _tsv([("", "HIGH", "audit", "a.py:1", "msg", "open", "", "", "")]),
        _tsv([("F1", "CRITICAL_SECRET", "audit", "a.py:1", "msg", "open", "", "", "")]),
        _tsv([("F1", "HIGH", "audit", "a.py:1", "msg", "WONTFIX_SECRET", "reason", "", "")]),
    ],
)
def test_bad_tsv_structure_and_enums_fail_closed(tmp_path: Path, content: str) -> None:
    debug_dir = _make_debug_dir(tmp_path)
    tsv_path = _write_tsv(debug_dir, content)
    rows, issues = parse_findings_tsv(tmp_path, tsv_path)
    assert rows == []
    assert any(rule == "triage-invalid" for rule, _, _ in issues)
    joined_msgs = " ".join(msg for _, msg, _ in issues)
    assert "CRITICAL_SECRET" not in joined_msgs
    assert "WONTFIX_SECRET" not in joined_msgs

    res = _validate(tmp_path, debug_dir)
    assert res.status == "IN_PROGRESS"
    assert any(rule == "triage-invalid" for rule, _, _ in res.issues)


def test_bad_duplicate_id_rejects_duplicate_row(tmp_path: Path) -> None:
    debug_dir = _make_debug_dir(tmp_path)
    tsv_path = _write_tsv(
        debug_dir,
        _tsv([
            ("F1", "HIGH", "audit", "a.py:1", "msg1", "open", "", "", ""),
            (" F1 ", "LOW", "audit", "a.py:2", "msg2", "open", "", "", ""),
        ]),
    )
    rows, issues = parse_findings_tsv(tmp_path, tsv_path)
    assert len(rows) == 1
    assert rows[0].line == 2
    assert any(rule == "triage-invalid" for rule, _, _ in issues)

    res = _validate(tmp_path, debug_dir)
    assert res.status == "IN_PROGRESS"
    assert any(rule == "triage-invalid" for rule, _, _ in res.issues)


@pytest.mark.parametrize("col_idx", [0, 2, 3, 4, 6, 8])
@pytest.mark.parametrize("payload", ["=SUM(A1)", "+1", "-foo", "@cmd", " =SUM(A1)", "\x01=SUM(A1)"])
def test_bad_formula_prefixes_rejected_in_free_text_and_id_commit_columns(
    tmp_path: Path,
    col_idx: int,
    payload: str,
) -> None:
    debug_dir = _make_debug_dir(tmp_path)
    row = ["F1", "LOW", "audit", "a.py:1", "clean summary", "deferred", "clean reason", "", ""]
    row[col_idx] = payload
    tsv_path = _write_tsv(debug_dir, _tsv([tuple(row)]))
    rows, issues = parse_findings_tsv(tmp_path, tsv_path)
    assert rows == []
    assert any(rule == "triage-invalid" and "'" in fix for rule, _, fix in issues)


@pytest.mark.parametrize("severity", ["HIGH", "MEDIUM"])
def test_bad_open_high_or_medium_blocks(tmp_path: Path, severity: str) -> None:
    debug_dir = _make_debug_dir(tmp_path)
    _write_tsv(
        debug_dir,
        _tsv([("F1", severity, "audit", "a.py:1", "Still broken", "open", "", "", "")]),
    )
    res = _validate(tmp_path, debug_dir)
    assert res.status == "IN_PROGRESS"
    assert any(rule == "triage-open" for rule, _, _ in res.issues)


@pytest.mark.parametrize("decision", ["deferred", "rejected"])
@pytest.mark.parametrize("reason", ["", "   ", "'", "'   "])
def test_bad_deferred_or_rejected_missing_reason(
    tmp_path: Path,
    decision: str,
    reason: str,
) -> None:
    debug_dir = _make_debug_dir(tmp_path)
    _write_tsv(
        debug_dir,
        _tsv([("F1", "LOW", "audit", "a.py:1", "Skipped", decision, reason, "", "")]),
    )
    res = _validate(tmp_path, debug_dir)
    assert res.status == "IN_PROGRESS"
    assert any(rule == "triage-missing-reason" for rule, _, _ in res.issues)


def test_bad_fixed_evidence_and_commit_rules(tmp_path: Path) -> None:
    _init_repo(tmp_path)
    debug_dir = _make_debug_dir(tmp_path)
    red_rec = _record(tmp_path, debug_dir, kind="red", exit_code=1)
    fail_rec = _record(tmp_path, debug_dir, kind="fail", exit_code=1)
    green_rec = _record(tmp_path, debug_dir, kind="green", exit_code=0)

    # Missing evidence
    _write_tsv(
        debug_dir,
        _tsv([("F1", "HIGH", "audit", "a.py:1", "Bug", "fixed", "", "", "pending")]),
    )
    res_missing = _validate(tmp_path, debug_dir)
    assert res_missing.status == "IN_PROGRESS"
    assert any(rule == "triage-missing-evidence" for rule, _, _ in res_missing.issues)

    # Red-only evidence
    _write_tsv(
        debug_dir,
        _tsv([("F1", "HIGH", "audit", "a.py:1", "Bug", "fixed", "", red_rec.id, "pending")]),
    )
    res_red = _validate(tmp_path, debug_dir)
    assert res_red.status == "IN_PROGRESS"
    assert any(rule == "triage-missing-evidence" for rule, _, _ in res_red.issues)

    # Diagnostic fail evidence
    _write_tsv(
        debug_dir,
        _tsv([("F1", "HIGH", "audit", "a.py:1", "Bug", "fixed", "", fail_rec.id, "pending")]),
    )
    res_fail = _validate(tmp_path, debug_dir)
    assert res_fail.status == "IN_PROGRESS"
    assert any(rule == "evidence-failed" for rule, _, _ in res_fail.issues)

    # Missing git commit
    _write_tsv(
        debug_dir,
        _tsv([
            ("F1", "HIGH", "audit", "a.py:1", "Bug", "fixed", "", green_rec.id, "deadbeef1234"),
        ]),
    )
    res_commit = _validate(tmp_path, debug_dir)
    assert res_commit.status == "IN_PROGRESS"
    assert any(rule == "work-missing-commit" for rule, _, _ in res_commit.issues)

    # Stale workspace evidence
    (tmp_path / "app.py").write_text("VALUE = 2\n", encoding="utf-8", newline="\n")
    _write_tsv(
        debug_dir,
        _tsv([("F1", "HIGH", "audit", "a.py:1", "Bug", "fixed", "", green_rec.id, "pending")]),
    )
    res_stale = _validate(tmp_path, debug_dir)
    assert res_stale.status == "STALE"
    assert any(rule == "evidence-stale" for rule, _, _ in res_stale.issues)

    # Committed fixed row whose green evidence came from a different commit -> STALE
    _git(tmp_path, "add", "app.py")
    _git(tmp_path, "commit", "-m", "feat: change value")
    second_commit = _git(tmp_path, "rev-parse", "HEAD").stdout.strip()
    _write_tsv(
        debug_dir,
        _tsv([("F1", "HIGH", "audit", "a.py:1", "Bug", "fixed", "", green_rec.id, second_commit)]),
    )
    res_commit_stale = _validate(tmp_path, debug_dir)
    assert res_commit_stale.status == "STALE"
    assert any(rule == "evidence-stale" for rule, _, _ in res_commit_stale.issues)

    # Tampered evidence log
    log_path = debug_dir / EVIDENCE_DIR / green_rec.log_file
    log_path.write_text("tampered\n", encoding="utf-8", newline="\n")
    res_tampered = _validate(tmp_path, debug_dir)
    assert any(rule == "evidence-tampered" for rule, _, _ in res_tampered.issues)


def test_errors_symlink_hardlink_utf16_dir_corrupt_json_and_non_git(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    debug_dir = _make_debug_dir(tmp_path)
    tsv_path = _write_tsv(debug_dir, _tsv([]))

    # UTF-16 BOM -> SafetyError
    tsv_path.write_bytes(codecs.BOM_UTF16_LE + _tsv([]).encode("utf-16-le"))
    with pytest.raises(SafetyError):
        parse_findings_tsv(tmp_path, tsv_path)

    # Restore valid file, test symlink refusal -> SafetyError
    _write_tsv(debug_dir, _tsv([]))
    real_is_symlink = Path.is_symlink

    def fake_symlink(self: Path) -> bool:
        if self.name == FINDINGS_FILENAME:
            return True
        return real_is_symlink(self)

    monkeypatch.setattr(Path, "is_symlink", fake_symlink)
    with pytest.raises(SafetyError):
        parse_findings_tsv(tmp_path, tsv_path)
    monkeypatch.setattr(Path, "is_symlink", real_is_symlink)

    # Hardlink refusal (os.lstat returning st_nlink=2) -> SafetyError
    real_lstat = os.lstat

    def fake_lstat(path: os.PathLike[str] | str) -> object:
        if Path(path).name == FINDINGS_FILENAME:
            return SimpleNamespace(st_nlink=2, st_reparse_tag=0)
        return real_lstat(path)

    monkeypatch.setattr(os, "lstat", fake_lstat)
    with pytest.raises(SafetyError):
        parse_findings_tsv(tmp_path, tsv_path)
    monkeypatch.setattr(os, "lstat", real_lstat)

    # Directory at findings.tsv -> ConfigError
    tsv_path.unlink()
    tsv_path.mkdir()
    with pytest.raises(ConfigError):
        parse_findings_tsv(tmp_path, tsv_path)
    tsv_path.rmdir()

    # Corrupt evidence JSON -> ConfigError
    ev_dir = debug_dir / EVIDENCE_DIR
    ev_dir.mkdir(parents=True, exist_ok=True)
    (ev_dir / "bad_ev.json").write_text("{broken", encoding="utf-8", newline="\n")
    _write_tsv(
        debug_dir,
        _tsv([("F1", "LOW", "audit", "a.py:1", "Check", "open", "", "bad_ev", "")]),
    )
    with pytest.raises(ConfigError):
        _validate(tmp_path, debug_dir)

    # Committed fixed row outside git repo -> GitError
    _write_tsv(
        debug_dir,
        _tsv([("F1", "HIGH", "audit", "a.py:1", "Bug", "fixed", "", "ev1", "abc1234")]),
    )
    with pytest.raises(GitError):
        _validate(tmp_path, debug_dir)
