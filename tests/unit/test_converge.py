"""Unit tests for vibe.core.converge."""

from __future__ import annotations

import codecs
import os
import re
import stat
import subprocess
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from vibe.core.converge import (
    ConvergenceGap,
    ConvergenceReport,
    append_remediation_report,
    run_convergence_audit,
)
from vibe.core.models import ConfigError, ExitCode, GitError, SafetyError


def _isolated_git_env() -> dict[str, str]:
    env = os.environ.copy()
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    env["GIT_AUTHOR_NAME"] = "Test User"
    env["GIT_AUTHOR_EMAIL"] = "test@example.com"
    env["GIT_COMMITTER_NAME"] = "Test User"
    env["GIT_COMMITTER_EMAIL"] = "test@example.com"
    env["GIT_AUTHOR_DATE"] = "2026-12-23T12:00:00Z"
    env["GIT_COMMITTER_DATE"] = "2026-12-23T12:00:00Z"
    return env


def _git(repo_root: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=repo_root,
        shell=False,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=_isolated_git_env(),
    )
    return proc.stdout.strip()


def _init_git_repo(repo_root: Path) -> None:
    repo_root.mkdir(parents=True, exist_ok=True)
    _git(repo_root, "init")
    _git(repo_root, "config", "user.email", "test@example.com")
    _git(repo_root, "config", "user.name", "Test User")


def _write_text(repo_root: Path, rel: str, content: str) -> Path:
    path = repo_root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\n")
    return path


def _write_bytes(repo_root: Path, rel: str, content: bytes) -> Path:
    path = repo_root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


def _commit_all(repo_root: Path, message: str) -> str:
    _git(repo_root, "add", ".")
    _git(repo_root, "commit", "-m", message)
    return _git(repo_root, "rev-parse", "HEAD")


def test_converged_spec_passes_and_leaves_append_target_untouched(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    _write_text(tmp_path, "README.md", "base\n")
    base_sha = _commit_all(tmp_path, "base")

    _write_text(
        tmp_path,
        "src/app.py",
        "APP_LIMIT: int = 10\n\nclass Runner:\n    pass\n\ndef run_app() -> None:\n    pass\n",
    )
    _write_text(tmp_path, "src/helper.ts", "export function buildHelper() { return 1; }\n")
    _write_text(tmp_path, "src/util.go", "package main\nfunc FormatUtil() string { return \"\" }\n")
    _write_text(tmp_path, "src/lib.rs", "pub fn compute_hash() -> u32 { 0 }\n")
    _write_text(tmp_path, "tests/test_app.py", "def test_ok():\n    assert True\n")
    spec = _write_text(
        tmp_path,
        "docs/specs/feature.md",
        "\n".join([
            "# Feature",
            "- [x] Implemented",
            "<!-- enforced: src/app.py::APP_LIMIT -->",
            "<!-- enforced: src/app.py::Runner -->",
            "<!-- enforced: src/app.py::run_app -->",
            "<!-- enforced: src/helper.ts::buildHelper -->",
            "<!-- enforced: src/util.go::FormatUtil -->",
            "<!-- enforced: src/lib.rs::compute_hash -->",
            "<!-- forbidden: src/app.py::os\\.system -->",
            "<!-- forbidden: src/absent.py::unused_token -->",
            "",
        ]),
    )
    plan = _write_text(
        tmp_path,
        ".vibe/work/s1/plan.md",
        "\n".join([
            "# Plan",
            "- **Owns:** src/app.py, src/*.ts, src/*.go, src/*.rs, tests/*.py, docs/specs/*.md",
            "",
        ]),
    )
    _commit_all(tmp_path, "feature")

    original = b"# Report\r\nexisting line\r\n"
    append_existing = _write_bytes(tmp_path, ".vibe/work/s1/report.md", original)
    mtime_before = append_existing.stat().st_mtime_ns
    append_missing = tmp_path / ".vibe/work/s1/never_created.md"

    report = run_convergence_audit(tmp_path, spec, plan_path=plan, base_ref=base_sha)

    assert report.spec_rel == "docs/specs/feature.md"
    assert report.converged is True
    assert report.gaps == ()
    assert append_remediation_report(tmp_path, append_existing, report) is False
    assert append_existing.read_bytes() == original
    assert append_existing.stat().st_mtime_ns == mtime_before
    assert append_remediation_report(tmp_path, append_missing, report) is False
    assert not append_missing.exists()


def test_checkboxes_ignored_flags_missing_and_partial(tmp_path: Path) -> None:
    _write_text(tmp_path, "src/app.py", "def existing() -> None:\n    pass\n")
    spec = _write_text(
        tmp_path,
        "docs/specs/feature.md",
        "\n".join([
            "# Feature",
            "- [x] All tasks done and verified",
            "- [ ] Optional item",
            "Run summary: everything passed!",
            "<!-- enforced: src/missing.py::go -->",
            "<!-- enforced: src/app.py::missing_symbol -->",
            "",
        ]),
    )
    plan = _write_text(
        tmp_path,
        ".vibe/work/s1/plan.md",
        "- **Owns:** src/absent_literal.py, src/empty_glob/*.py\n",
    )

    report = run_convergence_audit(tmp_path, spec, plan_path=plan)

    assert report.converged is False
    assert [(gap.category, gap.path, gap.marker) for gap in report.gaps] == [
        ("missing", "src/absent_literal.py", None),
        ("missing", "src/empty_glob/*.py", None),
        ("missing", "src/missing.py", "src/missing.py::go"),
        ("partial", "src/app.py", "src/app.py::missing_symbol"),
    ]


def test_forbidden_and_malformed_markers_flag_contradicts_without_source_echo(
    tmp_path: Path,
) -> None:
    secret = "SUPER_SECRET_RAW_VALUE_999"
    _write_text(tmp_path, "src/app.py", f'API_KEY = "{secret}"\n')
    spec = _write_text(
        tmp_path,
        "docs/specs/feature.md",
        "\n".join([
            "# Feature",
            "<!-- forbidden: src/app.py::API_KEY\\s*= -->",
            "<!-- forbidden: src/app.py::[unclosed -->",
            "<!-- forbidden: src/app.py::   -->",
            "<!-- forbidden: src/app.py -->",
            "<!-- forbidden: ../escape.py::foo -->",
            "<!-- enforced: ../escape.py::fn -->",
            "<!-- enforced: a\\b.py::fn -->",
            "<!-- enforced: /abs.py::fn -->",
            "<!-- enforced: dir/::fn -->",
            "<!-- enforced: C:/win.py::fn -->",
            "<!-- enforced: src/app.py -->",
            "<!-- enforced: src/app.py::a::b -->",
            "<!-- enforced: src/app.py::123bad -->",
            "<!-- enforced: src/app.py::bad\x07sym -->",
            "",
        ]),
    )

    report = run_convergence_audit(tmp_path, spec)

    assert report.converged is False
    assert len(report.gaps) == 14
    assert all(gap.category == "contradicts" for gap in report.gaps)
    for gap in report.gaps:
        assert secret not in gap.message
        assert secret not in gap.fix
        assert secret not in (gap.marker or "")

    target_hits = [gap for gap in report.gaps if gap.path == "src/app.py"]
    assert len(target_hits) == 1
    assert target_hits[0].marker == "src/app.py::API_KEY\\s*="

    # RedoS-prone forbidden regex fails closed as contradicts instead of hanging.
    redos_spec = _write_text(
        tmp_path,
        "docs/specs/redos.md",
        "<!-- forbidden: src/app.py::(a+)+$ -->\n"
        "<!-- enforced: .git/config::foo -->\n",
    )
    redos_report = run_convergence_audit(tmp_path, redos_spec)
    assert redos_report.converged is False
    assert len(redos_report.gaps) == 2
    assert all(gap.category == "contradicts" for gap in redos_report.gaps)

    # Backticks inside forbidden comments and fake fences inside HTML comments are safe.
    trick_spec = _write_text(
        tmp_path,
        "docs/specs/trick.md",
        "<!--\n```\n-->\n"
        "<!-- forbidden: src/app.py::`API_KEY` -->\n"
        "<!-- enforced: src/app.py::missing_after_comment -->\n",
    )
    trick_report = run_convergence_audit(tmp_path, trick_spec)
    assert trick_report.converged is False
    assert any(
        gap.category == "partial" and gap.marker == "src/app.py::missing_after_comment"
        for gap in trick_report.gaps
    )

    append_path = tmp_path / ".vibe/work/s1/findings.md"
    assert append_remediation_report(tmp_path, append_path, report) is True
    assert secret not in append_path.read_text(encoding="ascii")


def test_unrequested_flags_out_of_scope_changes_skipping_vibe_dir(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    _write_text(tmp_path, "src/owned.py", "def run() -> None:\n    pass\n")
    _write_text(tmp_path, "src/extra_dirty.py", "x = 1\n")
    spec = _write_text(
        tmp_path,
        "docs/specs/feature.md",
        "<!-- enforced: src/owned.py::run -->\n",
    )
    base_sha = _commit_all(tmp_path, "base")

    _write_text(tmp_path, "src/owned.py", "def run() -> int:\n    return 1\n")
    _write_text(tmp_path, "src/extra_committed.py", "y = 2\n")
    _write_text(tmp_path, ".vibe/work/s1/notes.md", "note\n")
    _commit_all(tmp_path, "changes")

    _write_text(tmp_path, "src/extra_dirty.py", "x = 2\n")
    _write_text(tmp_path, "src/extra_untracked.py", "z = 3\n")
    _write_text(tmp_path, ".vibe/state.json", "{}\n")

    plan = _write_text(
        tmp_path,
        ".vibe/work/s1/plan.md",
        "\n".join([
            "# Plan",
            "- **Owns:** src/owned.py",
            "<!-- - **Owns:** src/ignored_comment.py -->",
            "```markdown",
            "- **Owns:** src/ignored_fence.py",
            "```",
            "",
        ]),
    )

    report = run_convergence_audit(tmp_path, spec, plan_path=plan, base_ref=base_sha)

    assert report.converged is False
    assert [(gap.category, gap.path) for gap in report.gaps] == [
        ("unrequested", "src/extra_committed.py"),
        ("unrequested", "src/extra_dirty.py"),
        ("unrequested", "src/extra_untracked.py"),
    ]


def test_fence_and_inline_stripping_and_redos_speed(tmp_path: Path) -> None:
    _write_text(tmp_path, "src/real.py", "def ok() -> None:\n    pass\n")
    unclosed_enforced = "<!-- enforced: " * 5000
    mixed_unclosed = "<!-- enforced: src/real.py::ok -->" + ("<!-- enforced: " * 5000)
    unclosed_forbidden = "<!-- forbidden: " * 5000
    spec = _write_text(
        tmp_path,
        "docs/specs/feature.md",
        "\n".join([
            "```markdown",
            "<!-- enforced: src/fenced_bt.py::nope -->",
            "```",
            "~~~markdown",
            "<!-- enforced: src/fenced_tilde.py::nope -->",
            "~~~",
            "- item",
            "  ```markdown",
            "  <!-- enforced: src/indented_fence.py::nope -->",
            "```",
            "Inline `<!-- enforced: src/inline1.py::nope -->` and "
            "``<!-- forbidden: src/real.py::def -->`` ignored.",
            unclosed_enforced,
            unclosed_forbidden,
            mixed_unclosed,
            "",
        ]),
    )

    start = time.monotonic()
    report = run_convergence_audit(tmp_path, spec)
    elapsed = time.monotonic() - start

    assert elapsed < 1.0
    assert report.converged is True
    assert report.gaps == ()


def test_append_remediation_report_preserves_prior_bytes_and_ascii(tmp_path: Path) -> None:
    prior = b"Prior \xc3\xa9\r\nLine2\r\n"
    append_existing = _write_bytes(tmp_path, ".vibe/work/s1/report.md", prior)
    non_ascii_gap = ConvergenceGap(
        category="partial",
        path="src/caf\u00e9.py\nfake",
        marker="src/caf\u00e9.py::run",
        message="Missing symbol \u2014 detail\nline",
        fix="Add symbol",
    )
    report = ConvergenceReport(
        spec_rel="docs/specs/f.md",
        converged=False,
        gaps=(non_ascii_gap,),
    )

    assert append_remediation_report(tmp_path, append_existing, report) is True
    raw_after = append_existing.read_bytes()
    assert raw_after.startswith(prior)
    suffix = raw_after[len(prior) :]
    assert suffix.isascii()
    text = suffix.decode("ascii")
    assert re.search(r"^\n## Convergence Audit Findings \(\d{4}-\d{2}-\d{2}\)\n", text)
    assert "- [partial] src/caf\\xe9.py fake: Missing symbol \\u2014 detail line\n" in text

    brand_new = tmp_path / ".vibe/work/nested/new_dir/findings.md"
    assert append_remediation_report(tmp_path, brand_new, report) is True
    assert brand_new.read_bytes().isascii()


def test_append_remediation_report_refuses_unsafe_targets(tmp_path: Path) -> None:
    report = ConvergenceReport(
        spec_rel="docs/specs/f.md",
        converged=False,
        gaps=(
            ConvergenceGap(
                category="missing",
                path="src/x.py",
                marker="src/x.py::x",
                message="missing",
                fix="create",
            ),
        ),
    )
    (tmp_path / ".vibe/work/subdir").mkdir(parents=True)
    bad_targets = [
        tmp_path / "README.md",
        tmp_path / ".vibe/outside.md",
        tmp_path / ".vibe/work",
        tmp_path / ".vibe/work/.git/evil.md",
        tmp_path / ".vibe/work/../../escape.md",
        tmp_path / ".vibe/work/subdir",
    ]
    for bad in bad_targets:
        with pytest.raises(SafetyError) as exc_info:
            append_remediation_report(tmp_path, bad, report)
        assert exc_info.value.exit_code == ExitCode.ERROR

    assert not (tmp_path / "README.md").exists()
    assert not (tmp_path / ".vibe/outside.md").exists()


def test_hardlink_refusal_real_os_link(tmp_path: Path) -> None:
    other = _write_text(tmp_path, "other.txt", "def run() -> None:\n    pass\n")
    linked_spec = tmp_path / "docs/specs/linked.md"
    linked_spec.parent.mkdir(parents=True)
    os.link(other, linked_spec)
    with pytest.raises(SafetyError, match="Hardlink refused"):
        run_convergence_audit(tmp_path, linked_spec)

    linked_target = tmp_path / "src/linked.py"
    linked_target.parent.mkdir(parents=True)
    target_src = _write_text(tmp_path, "target_src.py", "def run() -> None:\n    pass\n")
    os.link(target_src, linked_target)
    spec = _write_text(tmp_path, "docs/specs/ok.md", "<!-- enforced: src/linked.py::run -->\n")
    with pytest.raises(SafetyError, match="Hardlink refused"):
        run_convergence_audit(tmp_path, spec)

    linked_plan = tmp_path / ".vibe/work/s1/plan.md"
    linked_plan.parent.mkdir(parents=True)
    plan_src = _write_text(tmp_path, "plan_src.md", "- **Owns:** src/linked.py\n")
    os.link(plan_src, linked_plan)
    plain_spec = _write_text(tmp_path, "docs/specs/plain.md", "# Plain\n")
    with pytest.raises(SafetyError, match="Hardlink refused"):
        run_convergence_audit(tmp_path, plain_spec, plan_path=linked_plan)

    linked_append = tmp_path / ".vibe/work/s1/report.md"
    append_src = _write_text(tmp_path, "append_src.md", "orig\n")
    os.link(append_src, linked_append)
    report = ConvergenceReport(
        spec_rel="docs/specs/plain.md",
        converged=False,
        gaps=(
            ConvergenceGap(
                category="missing",
                path="src/x.py",
                marker=None,
                message="missing",
                fix="fix",
            ),
        ),
    )
    with pytest.raises(SafetyError, match="Hardlink refused"):
        append_remediation_report(tmp_path, linked_append, report)


def test_symlink_and_reparse_point_refusal_mocked(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spec = _write_text(tmp_path, "docs/specs/feature.md", "# Spec\n")
    real_lstat = os.lstat
    real_fstat = os.fstat

    def _mock_symlink_lstat(path: os.PathLike[str] | str) -> object:
        st = real_lstat(path)
        if Path(path) == spec.resolve():
            return SimpleNamespace(
                st_mode=stat.S_IFLNK | 0o777,
                st_nlink=1,
                st_size=st.st_size,
                st_reparse_tag=0,
            )
        return st

    monkeypatch.setattr(os, "lstat", _mock_symlink_lstat)
    with pytest.raises(SafetyError, match="Symlink or junction refused"):
        run_convergence_audit(tmp_path, spec)

    for tag in (0xA0000003, 0xA000000C, 0xA000001D):

        def _mock_reparse_lstat(path: os.PathLike[str] | str, _tag: int = tag) -> object:
            st = real_lstat(path)
            if Path(path) == spec.resolve():
                return SimpleNamespace(
                    st_mode=st.st_mode,
                    st_nlink=1,
                    st_size=st.st_size,
                    st_reparse_tag=_tag,
                )
            return st

        monkeypatch.setattr(os, "lstat", _mock_reparse_lstat)
        with pytest.raises(SafetyError, match="Symlink or junction refused"):
            run_convergence_audit(tmp_path, spec)

    monkeypatch.setattr(os, "lstat", real_lstat)

    def _mock_fstat_hardlink(fd: int) -> object:
        st = real_fstat(fd)
        return SimpleNamespace(
            st_mode=st.st_mode,
            st_nlink=2,
            st_size=st.st_size,
            st_reparse_tag=0,
        )

    monkeypatch.setattr(os, "fstat", _mock_fstat_hardlink)
    with pytest.raises(SafetyError, match="Hardlink refused"):
        run_convergence_audit(tmp_path, spec)

    def _mock_fstat_oversize(fd: int) -> object:
        st = real_fstat(fd)
        return SimpleNamespace(
            st_mode=st.st_mode,
            st_nlink=1,
            st_size=2 * 1024 * 1024 + 1,
            st_reparse_tag=0,
        )

    monkeypatch.setattr(os, "fstat", _mock_fstat_oversize)
    with pytest.raises(SafetyError, match="byte limit"):
        run_convergence_audit(tmp_path, spec)


def test_encoding_missing_inputs_and_git_errors(tmp_path: Path) -> None:
    bad_utf8 = _write_bytes(tmp_path, "docs/specs/bad_utf8.md", b"\xff\xfe\x80")
    with pytest.raises(SafetyError, match="UTF-16|UTF-8"):
        run_convergence_audit(tmp_path, bad_utf8)

    raw_invalid_utf8 = _write_bytes(tmp_path, "docs/specs/raw_invalid.md", b"abc\x80def")
    with pytest.raises(SafetyError, match="Invalid UTF-8"):
        run_convergence_audit(tmp_path, raw_invalid_utf8)

    utf16 = _write_bytes(
        tmp_path,
        "docs/specs/utf16.md",
        codecs.BOM_UTF16_LE + "# Spec".encode("utf-16-le"),
    )
    with pytest.raises(SafetyError, match="UTF-16"):
        run_convergence_audit(tmp_path, utf16)

    utf32 = _write_bytes(
        tmp_path,
        "docs/specs/utf32.md",
        codecs.BOM_UTF32_LE + "# Spec".encode("utf-32-le"),
    )
    with pytest.raises(SafetyError, match="UTF-32"):
        run_convergence_audit(tmp_path, utf32)

    with pytest.raises(ConfigError) as missing_spec_exc:
        run_convergence_audit(tmp_path, tmp_path / "docs/specs/missing.md")
    assert missing_spec_exc.value.exit_code == ExitCode.ERROR

    spec_dir = tmp_path / "docs/specs/as_dir"
    spec_dir.mkdir(parents=True)
    with pytest.raises(ConfigError):
        run_convergence_audit(tmp_path, spec_dir)

    ok_spec = _write_text(tmp_path, "docs/specs/ok.md", "# Ok\n")
    with pytest.raises(ConfigError):
        run_convergence_audit(tmp_path, ok_spec, plan_path=tmp_path / ".vibe/work/missing.md")

    plan_dir = tmp_path / ".vibe/work/dir_plan"
    plan_dir.mkdir(parents=True)
    with pytest.raises(ConfigError):
        run_convergence_audit(tmp_path, ok_spec, plan_path=plan_dir)

    with pytest.raises(GitError) as non_git_exc:
        run_convergence_audit(tmp_path, ok_spec, base_ref="HEAD")
    assert non_git_exc.value.exit_code == ExitCode.ERROR

    _write_text(tmp_path, "src/mod.py", "def ok() -> None:\n    pass\n")
    walk_plan = _write_text(tmp_path, ".vibe/work/s1/plan.md", "- **Owns:** src/*.py\n")
    assert run_convergence_audit(tmp_path, ok_spec, plan_path=walk_plan).converged is True

    _init_git_repo(tmp_path)
    _commit_all(tmp_path, "init")
    with pytest.raises(GitError):
        run_convergence_audit(tmp_path, ok_spec, base_ref="no-such-ref")
    with pytest.raises(GitError):
        run_convergence_audit(tmp_path, ok_spec, plan_path=walk_plan, base_ref="--not-a-ref")
