"""Unit and CLI tests for verified evidence recording (`vibe check --record`)."""

import json
import os
import subprocess
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest

import vibe.core.evidence as evidence_mod
from vibe.cli import main
from vibe.core import (
    CONFIG_FILENAME,
    EVIDENCE_DIR,
    EVIDENCE_MAX_BYTES,
    EVIDENCE_MAX_LINES,
    ConfigError,
    SafetyError,
    compute_commit_content_sha256,
    compute_workspace_content_sha256,
    load_evidence,
    resolve_work_record_dir,
    sanitize_evidence_log,
    sha256_file,
    verify_evidence,
    write_evidence,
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


def _init_committed_repo(repo_dir: Path) -> str:
    _git(repo_dir, "init")
    _git(repo_dir, "config", "user.email", "test@example.com")
    _git(repo_dir, "config", "user.name", "Test User")
    assert main(["init", "-C", str(repo_dir)]) == 0
    _git(repo_dir, "add", "-A")
    _git(repo_dir, "commit", "-m", "chore: initial baseline")
    return _git(repo_dir, "rev-parse", "HEAD").stdout.strip()


def test_sanitize_evidence_log_boundaries_and_tail_caps(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_home = tmp_path / "home_alice"
    fake_repo = fake_home / "myrepo"
    fake_repo.mkdir(parents=True)

    def _fake_home() -> Path:
        return fake_home

    monkeypatch.setattr(Path, "home", _fake_home)

    repo_str = str(fake_repo)
    repo_posix = fake_repo.as_posix()
    repo_uri = fake_repo.resolve().as_uri()
    home_str = str(fake_home)
    tmp_str = str(Path(tempfile.gettempdir()))
    raw = (
        f"native={repo_str}/src/a.py\n"
        f"posix={repo_posix}/README.md\n"
        f"uri={repo_uri}\n"
        f"sibling={repo_str}2/keep.py and {repo_str}-old/keep.py and {repo_str}.d/keep.py\n"
        f"sentence={repo_str}.\n"
        f"home={home_str}/notes.txt\n"
        f"tmp={tmp_str}/scratch.log\n"
        "SUMMARY: PASS\n"
    )
    sanitized = sanitize_evidence_log(raw, repo_root=fake_repo)
    assert "<REPO>/src/a.py" in sanitized
    assert "<REPO>/README.md" in sanitized
    assert "uri=<REPO>" in sanitized
    assert "<REPO>2" not in sanitized
    assert "<REPO>-old" not in sanitized
    assert "<REPO>.d" not in sanitized
    assert f"<HOME>{os.sep}myrepo2/keep.py" in sanitized
    assert f"<HOME>{os.sep}myrepo-old/keep.py" in sanitized
    assert f"<HOME>{os.sep}myrepo.d/keep.py" in sanitized
    assert "sentence=<REPO>." in sanitized
    assert "<HOME>/notes.txt" in sanitized
    assert "<TMP>/scratch.log" in sanitized
    assert sanitized.endswith("SUMMARY: PASS\n")

    # Unicode .lower() expansion (\u0130) must not shift path indices
    unicode_raw = f"\u0130\u0130 {repo_str}/src/a.py\nSUMMARY: PASS\n"
    unicode_sanitized = sanitize_evidence_log(unicode_raw, repo_root=fake_repo)
    assert unicode_sanitized == "\u0130\u0130 <REPO>/src/a.py\nSUMMARY: PASS\n"

    # Relative ./tmp, ../tmp, and double-slash a//tmp must not match /tmp
    monkeypatch.setattr(tempfile, "gettempdir", lambda: "/tmp")
    posix_raw = "./tmp/a.py ../tmp/b.py a//tmp/c.py /tmp/d.py\n"
    posix_sanitized = sanitize_evidence_log(posix_raw, repo_root=fake_repo)
    assert "./tmp/a.py ../tmp/b.py a//tmp/c.py <TMP>/d.py\n" == posix_sanitized

    many_lines = "\n".join(f"line {idx}" for idx in range(300)) + "\nSUMMARY: PASS\n"
    capped_lines = sanitize_evidence_log(many_lines, repo_root=fake_repo)
    assert capped_lines.startswith("[truncated]\n")
    assert len(capped_lines.splitlines()) <= EVIDENCE_MAX_LINES
    assert capped_lines.endswith("SUMMARY: PASS\n")

    huge_bytes = "\n".join(f"{idx:04d} " + ("a" * 300) for idx in range(120)) + "\nSUMMARY: PASS\n"
    capped_bytes = sanitize_evidence_log(huge_bytes, repo_root=fake_repo)
    assert capped_bytes.startswith("[truncated]\n")
    assert len(capped_bytes.encode("utf-8")) <= EVIDENCE_MAX_BYTES
    assert len(capped_bytes.splitlines()) <= EVIDENCE_MAX_LINES
    assert capped_bytes.endswith("SUMMARY: PASS\n")

    # Single oversized multi-byte UTF-8 line stays <= EVIDENCE_MAX_BYTES
    huge_utf8 = ("\u00e9" * 15_000) + "\n"
    capped_utf8 = sanitize_evidence_log(huge_utf8, repo_root=fake_repo)
    assert capped_utf8.startswith("[truncated]\n")
    assert len(capped_utf8.encode("utf-8")) <= EVIDENCE_MAX_BYTES


def test_resolve_work_record_dir_containment_and_refusals(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    allowed_build = resolve_work_record_dir(tmp_path, Path(".vibe/work/build/v0-1-1/s1"))
    assert allowed_build == (tmp_path / ".vibe" / "work" / "build" / "v0-1-1" / "s1").resolve()

    allowed_debug = resolve_work_record_dir(tmp_path, Path(".vibe/work/debug/2026-12-22-bug"))
    assert allowed_debug == (tmp_path / ".vibe" / "work" / "debug" / "2026-12-22-bug").resolve()

    for bad_path in (
        Path(".vibe/work"),
        Path(".vibe"),
        Path("../outside"),
        Path(".git/hooks"),
        Path(".vibe/work/.GIT/hooks"),
        Path("src"),
    ):
        with pytest.raises(SafetyError):
            resolve_work_record_dir(tmp_path, bad_path)

    file_target = tmp_path / ".vibe" / "work" / "build" / "not_a_dir"
    file_target.parent.mkdir(parents=True)
    file_target.write_text("file\n", encoding="utf-8", newline="\n")
    with pytest.raises(SafetyError):
        resolve_work_record_dir(tmp_path, Path(".vibe/work/build/not_a_dir"))

    real_is_symlink = Path.is_symlink

    def fake_symlink(self: Path) -> bool:
        if self.name == "sym_work":
            return True
        return real_is_symlink(self)

    monkeypatch.setattr(Path, "is_symlink", fake_symlink)
    with pytest.raises(SafetyError):
        resolve_work_record_dir(tmp_path, Path(".vibe/work/build/sym_work"))


def test_workspace_and_commit_content_sha256_match_and_ignore_work_dir(tmp_path: Path) -> None:
    head = _init_committed_repo(tmp_path)

    ws_sha = compute_workspace_content_sha256(tmp_path)
    commit_sha = compute_commit_content_sha256(tmp_path, head)
    assert ws_sha == commit_sha

    work_file = tmp_path / ".vibe" / "work" / "build" / "v0-1-1" / "s1" / "plan.md"
    work_file.parent.mkdir(parents=True)
    work_file.write_text("# Plan\n", encoding="utf-8", newline="\n")
    assert compute_workspace_content_sha256(tmp_path) == commit_sha

    (tmp_path / "extra.txt").write_text("changed\n", encoding="utf-8", newline="\n")
    changed_sha = compute_workspace_content_sha256(tmp_path)
    assert changed_sha != commit_sha

    _git(tmp_path, "add", "extra.txt")
    _git(tmp_path, "commit", "-m", "feat: add extra")
    new_head = _git(tmp_path, "rev-parse", "HEAD").stdout.strip()
    assert compute_commit_content_sha256(tmp_path, new_head) == changed_sha
    assert compute_commit_content_sha256(tmp_path, head) == ws_sha

    # Git tree symlink entry (mode 120000) MUST fail closed with SafetyError
    blob_oid = _git(tmp_path, "hash-object", "-w", "extra.txt").stdout.strip()
    _git(tmp_path, "update-index", "--add", "--cacheinfo", f"120000,{blob_oid},sym_link")
    _git(tmp_path, "commit", "-m", "test: symlink tree entry")
    sym_head = _git(tmp_path, "rev-parse", "HEAD").stdout.strip()
    with pytest.raises(SafetyError):
        compute_commit_content_sha256(tmp_path, sym_head)


def test_content_sha256_works_in_git_subdirectory(tmp_path: Path) -> None:
    _git(tmp_path, "init")
    _git(tmp_path, "config", "user.email", "test@example.com")
    _git(tmp_path, "config", "user.name", "Test User")
    (tmp_path / "README.md").write_text("root readme\n", encoding="utf-8", newline="\n")
    sub = tmp_path / "packages" / "app"
    sub.mkdir(parents=True)
    (sub / "README.md").write_text("sub readme\n", encoding="utf-8", newline="\n")
    (sub / "mod.py").write_text("VALUE = 1\n", encoding="utf-8", newline="\n")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-m", "chore: monorepo subdir")
    head = _git(tmp_path, "rev-parse", "HEAD").stdout.strip()

    sub_ws = compute_workspace_content_sha256(sub)
    sub_commit = compute_commit_content_sha256(sub, head)
    root_ws = compute_workspace_content_sha256(tmp_path)
    assert sub_ws == sub_commit
    assert sub_ws != root_ws


def test_write_evidence_unborn_head_collision_suffix_and_hardlink_refusal(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _git(tmp_path, "init")
    (tmp_path / "a.txt").write_text("hello\n", encoding="utf-8", newline="\n")
    work_dir = tmp_path / ".vibe" / "work" / "build" / "v0-1-1" / "unborn"

    rec1 = write_evidence(
        tmp_path,
        work_dir,
        kind="green",
        stage="fast",
        gate=None,
        recorded_exit_code=0,
        raw_log_text="[PASS] doc-check\nSUMMARY: PASS\n",
    )
    assert rec1.git_head is None
    loaded, issues = verify_evidence(
        tmp_path,
        work_dir,
        rec1.id,
        expected_content_sha256=compute_workspace_content_sha256(tmp_path),
    )
    assert loaded == rec1
    assert issues == []

    # Collision suffix (_2) when evidence files already exist for the base ID
    fixed_base = "20261222T000000000000Z_green"
    ev_dir = work_dir / EVIDENCE_DIR
    (ev_dir / f"{fixed_base}.json").write_text("{}\n", encoding="utf-8", newline="\n")

    class _FixedDatetime:
        @staticmethod
        def now(_tz: object = None) -> object:
            class _Stamp:
                def strftime(self, fmt: str) -> str:
                    if "%f" in fmt:
                        return "20261222T000000000000Z"
                    return "2026-12-22T00:00:00Z"

            return _Stamp()

    monkeypatch.setattr(evidence_mod, "datetime", _FixedDatetime)
    rec2 = write_evidence(
        tmp_path,
        work_dir,
        kind="green",
        stage="fast",
        gate=None,
        recorded_exit_code=0,
        raw_log_text="[PASS] doc-check\nSUMMARY: PASS\n",
    )
    assert rec2.id == f"{fixed_base}_2"

    # Hardlink refusal on evidence write
    donor = tmp_path / "donor.log"
    donor.write_text("donor\n", encoding="utf-8", newline="\n")
    hardlink_id = "hardlinked_green"
    hardlink_log = ev_dir / f"{hardlink_id}.log"
    os.link(donor, hardlink_log)

    def _fixed_next_id(_dir: Path, _kind: object) -> tuple[str, str]:
        return hardlink_id, "2026-12-22T00:00:00Z"

    monkeypatch.setattr(evidence_mod, "_next_evidence_id", _fixed_next_id)
    with pytest.raises(SafetyError):
        write_evidence(
            tmp_path,
            work_dir,
            kind="green",
            stage="fast",
            gate=None,
            recorded_exit_code=0,
            raw_log_text="[PASS] doc-check\nSUMMARY: PASS\n",
        )


def test_check_record_green_fail_red_and_error_semantics(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _init_committed_repo(tmp_path)
    capsys.readouterr()
    work_rel = ".vibe/work/build/v0-1-1/s1"

    # 1. Clean repo -> green evidence, exit 0
    green_code = main(
        ["check", "--stage", "fast", "--record", work_rel, "--json", "-C", str(tmp_path)]
    )
    green_payload = json.loads(capsys.readouterr().out.strip())
    assert green_code == 0
    assert green_payload["status"] == "pass"
    rec_gate = [g for g in green_payload["gates"] if g["id"] == "record"][0]
    green_id = Path(rec_gate["findings"][0]["path"]).stem
    green_rec = load_evidence(tmp_path, tmp_path / work_rel, green_id)
    assert green_rec is not None
    assert green_rec.kind == "green"
    assert green_rec.recorded_exit_code == 0
    log_path = tmp_path / work_rel / EVIDENCE_DIR / green_rec.log_file
    assert sha256_file(log_path, root=tmp_path) == green_rec.output_sha256
    assert green_rec.content_sha256 == compute_workspace_content_sha256(tmp_path)

    # 2. Clean repo with --expect-fail -> exit 1 and writes NO new evidence
    before_files = set((tmp_path / work_rel / EVIDENCE_DIR).iterdir())
    unexpected_pass = main(
        [
            "check",
            "--stage",
            "fast",
            "--record",
            work_rel,
            "--expect-fail",
            "-C",
            str(tmp_path),
        ]
    )
    unexpected_out = capsys.readouterr().out
    assert unexpected_pass == 1
    assert "expected-failure-passed" in unexpected_out
    assert set((tmp_path / work_rel / EVIDENCE_DIR).iterdir()) == before_files

    # 3. Failing repo without --expect-fail -> exit 1 and writes diagnostic fail evidence
    (tmp_path / "README.md").write_text("[Broken](missing.md)\n", encoding="utf-8", newline="\n")
    fail_code = main(
        ["check", "--stage", "fast", "--record", work_rel, "--json", "-C", str(tmp_path)]
    )
    fail_payload = json.loads(capsys.readouterr().out.strip())
    assert fail_code == 1
    fail_gate = [g for g in fail_payload["gates"] if g["id"] == "record"][0]
    fail_id = Path(fail_gate["findings"][0]["path"]).stem
    fail_rec = load_evidence(tmp_path, tmp_path / work_rel, fail_id)
    assert fail_rec is not None
    assert fail_rec.kind == "fail"
    assert fail_rec.recorded_exit_code == 1

    # 4. Failing repo with --expect-fail -> exit 0 and writes red evidence
    red_code = main(
        [
            "check",
            "--stage",
            "fast",
            "--record",
            work_rel,
            "--expect-fail",
            "--json",
            "-C",
            str(tmp_path),
        ]
    )
    red_payload = json.loads(capsys.readouterr().out.strip())
    assert red_code == 0
    red_gate = [g for g in red_payload["gates"] if g["id"] == "record"][0]
    red_id = Path(red_gate["findings"][0]["path"]).stem
    red_rec = load_evidence(tmp_path, tmp_path / work_rel, red_id)
    assert red_rec is not None
    assert red_rec.kind == "red"
    assert red_rec.recorded_exit_code == 1

    # 5. --expect-fail without --record -> exit 2
    assert main(["check", "--expect-fail", "-C", str(tmp_path)]) == 2
    assert "[ERR]" in capsys.readouterr().err

    # 6. --record escaping .vibe/work -> exit 2
    assert main(["check", "--record", "../escape", "-C", str(tmp_path)]) == 2
    assert "[ERR]" in capsys.readouterr().err

    # 7. Tool/config error (exit 2) is never masked by --record or --expect-fail
    (tmp_path / CONFIG_FILENAME).write_text("not = [valid toml\n", encoding="utf-8", newline="\n")
    assert (
        main(["check", "--record", work_rel, "--expect-fail", "-C", str(tmp_path)]) == 2
    )
    assert "[ERR]" in capsys.readouterr().err


def test_verify_evidence_detects_missing_tampered_stale_and_corrupt_json(tmp_path: Path) -> None:
    _init_committed_repo(tmp_path)
    work_dir = tmp_path / ".vibe" / "work" / "build" / "v0-1-1" / "s1"

    rec = write_evidence(
        tmp_path,
        work_dir,
        kind="green",
        stage="full",
        gate=None,
        recorded_exit_code=0,
        raw_log_text="[PASS] doc-check\nSUMMARY: PASS\n",
    )

    loaded, issues = verify_evidence(
        tmp_path,
        work_dir,
        rec.id,
        expected_content_sha256=rec.content_sha256,
    )
    assert loaded == rec
    assert issues == []

    # Stale content hash
    _, stale_issues = verify_evidence(
        tmp_path,
        work_dir,
        rec.id,
        expected_content_sha256="0" * 64,
    )
    assert any(rule == "evidence-stale" for rule, _, _ in stale_issues)

    # Tampered log
    log_path = work_dir / EVIDENCE_DIR / rec.log_file
    log_path.write_text("forged output\n", encoding="utf-8", newline="\n")
    _, tampered_issues = verify_evidence(tmp_path, work_dir, rec.id)
    assert any(rule == "evidence-tampered" for rule, _, _ in tampered_issues)

    # Missing log
    log_path.unlink()
    _, missing_log_issues = verify_evidence(tmp_path, work_dir, rec.id)
    assert any(rule == "evidence-missing" for rule, _, _ in missing_log_issues)

    # Invalid ID syntax (separators or '..') -> evidence-missing / ConfigError
    for bad_id in ("../escape", "a..b", "1.."):
        _, bad_id_issues = verify_evidence(tmp_path, work_dir, bad_id)
        assert any(rule == "evidence-missing" for rule, _, _ in bad_id_issues)
        with pytest.raises(ConfigError):
            load_evidence(tmp_path, work_dir, bad_id)

    # Cross-log swap (log_file != <id>.log) -> ConfigError (exit 2)
    json_path = work_dir / EVIDENCE_DIR / f"{rec.id}.json"
    swapped_data = rec.to_dict()
    swapped_data["log_file"] = "other.log"
    json_path.write_text(json.dumps(swapped_data) + "\n", encoding="utf-8", newline="\n")
    with pytest.raises(ConfigError):
        verify_evidence(tmp_path, work_dir, rec.id)

    # Corrupt JSON -> ConfigError (exit 2)
    json_path.write_text("{broken json", encoding="utf-8", newline="\n")
    with pytest.raises(ConfigError):
        verify_evidence(tmp_path, work_dir, rec.id)


def test_load_and_verify_evidence_refuse_hardlinks(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _init_committed_repo(tmp_path)
    work_dir = tmp_path / ".vibe" / "work" / "build" / "v0-1-1" / "s1"
    rec = write_evidence(
        tmp_path,
        work_dir,
        kind="green",
        stage="full",
        gate=None,
        recorded_exit_code=0,
        raw_log_text="[PASS] doc-check\nSUMMARY: PASS\n",
    )
    json_resolved = (work_dir / EVIDENCE_DIR / f"{rec.id}.json").resolve()
    log_resolved = (work_dir / EVIDENCE_DIR / rec.log_file).resolve()
    real_lstat = os.lstat

    def fake_json_lstat(path: str | os.PathLike[str]) -> object:
        if Path(path) == json_resolved:
            return SimpleNamespace(st_nlink=2, st_reparse_tag=0)
        return real_lstat(path)

    monkeypatch.setattr(os, "lstat", fake_json_lstat)
    with pytest.raises(SafetyError, match="Hardlink refused"):
        load_evidence(tmp_path, work_dir, rec.id)
    with pytest.raises(SafetyError, match="Hardlink refused"):
        verify_evidence(tmp_path, work_dir, rec.id)

    def fake_log_lstat(path: str | os.PathLike[str]) -> object:
        if Path(path) == log_resolved:
            return SimpleNamespace(st_nlink=2, st_reparse_tag=0)
        return real_lstat(path)

    monkeypatch.setattr(os, "lstat", fake_log_lstat)
    with pytest.raises(SafetyError, match="Hardlink refused"):
        verify_evidence(tmp_path, work_dir, rec.id)
