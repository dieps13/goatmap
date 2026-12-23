"""Unit tests for vibe.gates.commit_check."""

import json
import os
import stat
import types
from pathlib import Path

import pytest

from vibe.core import (
    CommandsConfig,
    GatesConfig,
    PathsConfig,
    RepoConfig,
    VibeConfig,
)
from vibe.gates.commit_check import run_commit_check


def _config() -> VibeConfig:
    return VibeConfig(
        version=1,
        repo=RepoConfig(),
        paths=PathsConfig(),
        gates=GatesConfig(),
        commands=CommandsConfig(),
    )


def _write_msg(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\n")
    return path


def _assert_not_echoed(result_dict: dict[str, object], forbidden: tuple[str, ...]) -> None:
    serialized = json.dumps(result_dict)
    for token in forbidden:
        assert token not in serialized


def test_commit_check_skips_when_optional_and_file_omitted(tmp_path: Path) -> None:
    result = run_commit_check(tmp_path, _config(), commit_msg_file=None, required=False)

    assert result.id == "commit-check"
    assert result.status == "skip"
    assert len(result.findings) == 1
    assert result.findings[0].rule == "commit-msg-file-skipped"


def test_commit_check_errors_when_required_and_file_omitted(tmp_path: Path) -> None:
    result = run_commit_check(tmp_path, _config(), commit_msg_file=None, required=True)

    assert result.status == "error"
    assert len(result.findings) == 1
    assert result.findings[0].rule == "commit-check-error"


@pytest.mark.parametrize(
    "commit_type",
    ["feat", "fix", "refactor", "perf", "style", "test", "docs", "build", "ops", "chore"],
)
def test_commit_check_accepts_all_ten_types(tmp_path: Path, commit_type: str) -> None:
    msg = _write_msg(tmp_path / "COMMIT_EDITMSG", f"{commit_type}: update module\n")

    result = run_commit_check(tmp_path, _config(), commit_msg_file=msg)

    assert result.status == "pass"
    assert result.findings == ()


@pytest.mark.parametrize(
    "content",
    [
        "feat(core): add commit check gate\n\nExplain rationale here.\n",
        "feat(core)!: drop legacy flag\n\nBREAKING CHANGE: flag removed\n",
        "fix!: 123 edge case resolved\n",
        "feat: " + "a" * 94 + "\n",
        "Merge branch 'main' into feature\n",
        'Revert "feat: old behavior"\n',
        (
            "# leading comment\n"
            "\n"
            "docs(specs): clarify contract\n"
            "\n"
            "Body line.\n"
            "# ------------------------ >8 ------------------------\n"
            "Ignored diff text that would fail format checks.\n"
            "NOT A VALID HEADER.\n"
        ),
        (
            "feat(gates): trim scissors variant\n"
            "# --- >8 ---\n"
            "anything after scissors\n"
        ),
    ],
)
def test_commit_check_passes_valid_messages_and_exemptions(
    tmp_path: Path, content: str
) -> None:
    msg = _write_msg(tmp_path / "COMMIT_EDITMSG", content)

    result = run_commit_check(tmp_path, _config(), commit_msg_file=msg)

    assert result.status == "pass"
    assert result.findings == ()


def test_commit_check_supports_utf8_bom_and_relative_path(tmp_path: Path) -> None:
    msg = tmp_path / ".git" / "COMMIT_EDITMSG"
    msg.parent.mkdir(parents=True, exist_ok=True)
    msg.write_bytes(b"\xef\xbb\xbfchore: save with bom\r\n")

    result = run_commit_check(tmp_path, _config(), commit_msg_file=Path(".git/COMMIT_EDITMSG"))

    assert result.status == "pass"
    assert result.findings == ()


def test_commit_check_supports_external_linked_worktree_path(tmp_path: Path) -> None:
    repo_root = tmp_path / "worktree"
    repo_root.mkdir()
    external_msg = _write_msg(
        tmp_path / "main-git" / "worktrees" / "wt1" / "COMMIT_EDITMSG",
        "feat(worktree): validate external editmsg\n\nBody paragraph.\n",
    )

    result = run_commit_check(repo_root, _config(), commit_msg_file=external_msg)

    assert result.status == "pass"
    assert result.findings == ()


def test_commit_check_fails_empty_after_stripping_comments_and_scissors(tmp_path: Path) -> None:
    msg = _write_msg(
        tmp_path / "COMMIT_EDITMSG",
        (
            "# Please enter the commit message\n"
            "   \n"
            "# ------------------------ >8 ------------------------\n"
            "feat: hidden behind scissors\n"
        ),
    )

    result = run_commit_check(tmp_path, _config(), commit_msg_file=msg)

    assert result.status == "fail"
    assert len(result.findings) == 1
    assert result.findings[0].rule == "commit-empty"
    _assert_not_echoed(result.to_dict(), ("hidden behind scissors", "Please enter"))


@pytest.mark.parametrize(
    ("content", "expected_rule", "secret_token"),
    [
        ("Added new feature.\n", "commit-header-format", "Added new feature"),
        ("wip: temp secret-token-123\n", "commit-type-invalid", "secret-token-123"),
        ("feat: Uppercase start\n", "commit-header-format", "Uppercase start"),
        ("feat: ends with period.\n", "commit-header-trailing-period", "ends with period"),
        ("feat(bad scope): spaces in scope\n", "commit-header-format", "bad scope"),
        ("feat(): empty scope\n", "commit-header-format", "empty scope"),
        ("feat:  double space body\n", "commit-header-format", "double space body"),
        ("feat: " + "x" * 95 + "\n", "commit-header-too-long", "x" * 20),
        (
            "feat: valid header\nsecret-body-line\n",
            "commit-body-blank-line",
            "secret-body-line",
        ),
        (
            "feat: valid header\n# comment line\nsecret-after-comment\n",
            "commit-body-blank-line",
            "secret-after-comment",
        ),
        (
            "feat: control\x07secret\n",
            "commit-control-char",
            "secret",
        ),
        (
            "feat: valid header\n\nbody\x1b[31msecret-ansi\n",
            "commit-control-char",
            "secret-ansi",
        ),
    ],
)
def test_commit_check_rejects_invalid_messages_without_echoing_text(
    tmp_path: Path,
    content: str,
    expected_rule: str,
    secret_token: str,
) -> None:
    msg = _write_msg(tmp_path / "COMMIT_EDITMSG", content)

    result = run_commit_check(tmp_path, _config(), commit_msg_file=msg)

    assert result.status == "fail"
    assert any(finding.rule == expected_rule for finding in result.findings)
    _assert_not_echoed(result.to_dict(), (secret_token,))


def test_commit_check_errors_on_missing_directory_and_oversized_file(tmp_path: Path) -> None:
    missing = run_commit_check(tmp_path, _config(), commit_msg_file=tmp_path / "missing")
    assert missing.status == "error"
    assert missing.findings[0].rule == "commit-check-error"

    directory = tmp_path / "adir"
    directory.mkdir()
    dir_result = run_commit_check(tmp_path, _config(), commit_msg_file=directory)
    assert dir_result.status == "error"
    assert dir_result.findings[0].rule == "commit-check-error"

    oversized = tmp_path / "big_msg"
    oversized.write_bytes(b"feat: ok\n\n" + (b"a" * 65536))
    big_result = run_commit_check(tmp_path, _config(), commit_msg_file=oversized)
    assert big_result.status == "error"
    assert big_result.findings[0].rule == "commit-check-error"


def test_commit_check_errors_on_invalid_utf8_and_utf16_bom(tmp_path: Path) -> None:
    utf16_file = tmp_path / "utf16_msg"
    utf16_file.write_bytes("feat: hello\n".encode("utf-16"))
    res_utf16 = run_commit_check(tmp_path, _config(), commit_msg_file=utf16_file)
    assert res_utf16.status == "error"
    assert res_utf16.findings[0].rule == "commit-check-error"

    bad_utf8 = tmp_path / "bad_utf8_msg"
    bad_utf8.write_bytes(b"feat: \xff\xfe bad\n")
    res_bad = run_commit_check(tmp_path, _config(), commit_msg_file=bad_utf8)
    assert res_bad.status == "error"
    assert res_bad.findings[0].rule == "commit-check-error"


def test_commit_check_rejects_bare_cr_control_char(tmp_path: Path) -> None:
    msg = tmp_path / "cr_msg"
    msg.write_bytes(b"feat: ok\r\rbody\n")
    result = run_commit_check(tmp_path, _config(), commit_msg_file=msg)
    assert result.status == "fail"
    assert any(finding.rule == "commit-control-char" for finding in result.findings)


def test_commit_check_errors_on_hardlink(tmp_path: Path) -> None:
    source = _write_msg(tmp_path / "source_msg", "feat: hardlink test\n")
    linked = tmp_path / "linked_msg"
    os.link(source, linked)

    result = run_commit_check(tmp_path, _config(), commit_msg_file=linked)

    assert result.status == "error"
    assert result.findings[0].rule == "commit-check-error"


def test_commit_check_errors_on_symlink_and_reparse_point(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    msg = _write_msg(tmp_path / "COMMIT_EDITMSG", "feat: symlink test\n")
    original_lstat = os.lstat

    def fake_symlink_lstat(path: os.PathLike[str] | str) -> os.stat_result | types.SimpleNamespace:
        if Path(path).name == "COMMIT_EDITMSG":
            return types.SimpleNamespace(
                st_mode=stat.S_IFLNK | 0o777,
                st_nlink=1,
                st_size=20,
                st_reparse_tag=0,
            )
        return original_lstat(path)

    monkeypatch.setattr(os, "lstat", fake_symlink_lstat)
    sym_result = run_commit_check(tmp_path, _config(), commit_msg_file=msg)
    assert sym_result.status == "error"
    assert sym_result.findings[0].rule == "commit-check-error"

    def fake_junction_lstat(path: os.PathLike[str] | str) -> os.stat_result | types.SimpleNamespace:
        if Path(path).name == "ext_git":
            return types.SimpleNamespace(
                st_mode=stat.S_IFDIR | 0o755,
                st_nlink=1,
                st_size=0,
                st_reparse_tag=0xA0000003,
            )
        return original_lstat(path)

    ext_msg = _write_msg(tmp_path / "ext_git" / "EDITMSG", "feat: junction test\n")
    monkeypatch.setattr(os, "lstat", fake_junction_lstat)
    junc_result = run_commit_check(tmp_path / "repo", _config(), commit_msg_file=ext_msg)
    assert junc_result.status == "error"
    assert junc_result.findings[0].rule == "commit-check-error"


def test_commit_check_errors_on_relative_traversal(tmp_path: Path) -> None:
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    _write_msg(tmp_path / "outside_msg", "feat: escaped\n")

    result = run_commit_check(repo_root, _config(), commit_msg_file=Path("../outside_msg"))

    assert result.status == "error"
    assert result.findings[0].rule == "commit-check-error"
