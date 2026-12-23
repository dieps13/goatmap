"""Unit tests for vibe.gates.shortcut_debt."""

import json
import os
import stat
import subprocess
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
from vibe.gates.shortcut_debt import run_shortcut_debt

_TAG = "short" + "cut:"
_TAG_UPPER = "SHORT" + "CUT:"


def _config() -> VibeConfig:
    return VibeConfig(
        version=1,
        repo=RepoConfig(),
        paths=PathsConfig(),
        gates=GatesConfig(),
        commands=CommandsConfig(),
    )


def _git(repo_root: Path, *args: str) -> None:
    subprocess.run(
        ["git", *args],
        cwd=repo_root,
        shell=False,
        check=True,
        capture_output=True,
    )


def _init_repo(repo_root: Path, files: dict[str, str] | None = None) -> None:
    _git(repo_root, "init")
    _git(repo_root, "config", "user.email", "test@example.com")
    _git(repo_root, "config", "user.name", "Test User")
    seed_files = files or {"README.md": "seed\n"}
    for rel, content in seed_files.items():
        path = repo_root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    _git(repo_root, "add", ".")
    _git(repo_root, "commit", "-m", "initial")


def _assert_redacted(result_dict: dict[str, object], forbidden: tuple[str, ...]) -> None:
    serialized = json.dumps(result_dict)
    for token in forbidden:
        assert token not in serialized


def test_shortcut_debt_passes_valid_comments_and_ignores_non_comments(tmp_path: Path) -> None:
    _init_repo(
        tmp_path,
        {
            "app.py": (
                f"x = 1  # {_TAG} linear scan <= 500 files, switch to index at 1000\n"
                f"msg = '{_TAG} literal string with no delimiter'\n"
                f"url = 'https://example.com/{_TAG} url value'\n"
                f"flag = 'cli --{_TAG} not a sql comment'\n"
            ),
            "web.js": f"// {_TAG} cache in dict, add LRU above 10k entries\n",
            "style.css": f"/* {_TAG} inline rule, extract theme at 5 components */\n",
            "query.sql": (
                "SELECT 1;\n"
                f"-- {_TAG} full table scan, add index above 100k rows\n"
            ),
            "docs/guide.md": f"# {_TAG} prose example without comma\n",
            "notes.txt": f"// {_TAG} txt prose example\n",
            "notes.rst": f"-- {_TAG} rst prose example\n",
            ".vibe/state.py": f"# {_TAG} internal state ignored\n",
        },
    )
    (tmp_path / "bin.dat").write_bytes(f"hdr\x00# {_TAG} binary ignored\n".encode("ascii"))
    (tmp_path / "huge.py").write_bytes(
        f"# {_TAG} oversized ignored\n".encode("ascii") + (b"a" * (2 * 1024 * 1024))
    )

    result = run_shortcut_debt(tmp_path, _config())

    assert result.id == "shortcut-debt"
    assert result.status == "pass"
    assert result.findings == ()


@pytest.mark.parametrize(
    ("filename", "content", "forbidden"),
    [
        ("a.py", f"# {_TAG} quick hack SECRET_PAYLOAD\n", ("quick hack", "SECRET_PAYLOAD")),
        ("a.py", f"# {_TAG_UPPER}\n", (_TAG_UPPER[:-1],)),
        (
            "a.py",
            f"# {_TAG} , upgrade later SECRET_PAYLOAD\n",
            ("upgrade later", "SECRET_PAYLOAD"),
        ),
        ("a.js", f"// {_TAG} temporary,   \n", ("temporary",)),
        ("a.js", f"// {_TAG} SECRET_PAYLOAD\n", ("SECRET_PAYLOAD",)),
        ("a.css", f"/* {_TAG} only limit */\n", ("only limit",)),
        (
            "a.css",
            f"/* {_TAG} missing comma */ const x = func(a, b);\n",
            ("missing comma", "const x"),
        ),
        ("a.sql", f"-- {_TAG}\n", (f"-- {_TAG[:-1]}",)),
        ("a.sql", f"SELECT 1 -- {_TAG} bad SECRET_PAYLOAD\n", ("SELECT 1", "SECRET_PAYLOAD")),
        (
            "a.py",
            f"url = 'https://example.com'  # {_TAG} bad SECRET_PAYLOAD\n",
            ("example.com", "SECRET_PAYLOAD"),
        ),
    ],
)
def test_shortcut_debt_flags_missing_trigger_and_redacts_source(
    tmp_path: Path,
    filename: str,
    content: str,
    forbidden: tuple[str, ...],
) -> None:
    _init_repo(tmp_path, {filename: content})

    result = run_shortcut_debt(tmp_path, _config())

    assert result.status == "fail"
    assert len(result.findings) == 1
    finding = result.findings[0]
    assert finding.path == filename
    assert finding.line == 1
    assert finding.rule == "shortcut-no-trigger"
    assert finding.fix == "Use 'shortcut: <limit>, <when to upgrade>'"
    _assert_redacted(result.to_dict(), forbidden)


def test_shortcut_debt_errors_on_non_git_directory(tmp_path: Path) -> None:
    result = run_shortcut_debt(tmp_path, _config())

    assert result.status == "error"
    assert len(result.findings) == 1
    assert result.findings[0].rule == "shortcut-debt-error"


def test_shortcut_debt_errors_on_invalid_utf8_and_utf16(tmp_path: Path) -> None:
    _init_repo(tmp_path)
    (tmp_path / "bad.py").write_bytes(b"# ok\n\xff\xfe bad\n")
    res_bad = run_shortcut_debt(tmp_path, _config())
    assert res_bad.status == "error"
    assert res_bad.findings[0].rule == "shortcut-debt-error"

    (tmp_path / "bad.py").unlink()
    (tmp_path / "utf16.py").write_bytes(f"# {_TAG} broken\n".encode("utf-16"))
    res_utf16 = run_shortcut_debt(tmp_path, _config())
    assert res_utf16.status == "error"
    assert res_utf16.findings[0].rule == "shortcut-debt-error"


def test_shortcut_debt_errors_on_hardlink(tmp_path: Path) -> None:
    _init_repo(tmp_path)
    source = tmp_path / "orig.py"
    source.write_text("x = 1\n", encoding="utf-8")
    os.link(source, tmp_path / "linked.py")

    result = run_shortcut_debt(tmp_path, _config())

    assert result.status == "error"
    assert result.findings[0].rule == "shortcut-debt-error"


def test_shortcut_debt_errors_on_symlink_and_reparse_point(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _init_repo(tmp_path, {"target.py": "x = 1\n"})
    original_is_symlink = Path.is_symlink

    def fake_is_symlink(self: Path) -> bool:
        if self.name == "target.py":
            return True
        return original_is_symlink(self)

    monkeypatch.setattr(Path, "is_symlink", fake_is_symlink)
    sym_result = run_shortcut_debt(tmp_path, _config())
    assert sym_result.status == "error"
    assert sym_result.findings[0].rule == "shortcut-debt-error"

    monkeypatch.setattr(Path, "is_symlink", original_is_symlink)
    original_lstat = os.lstat

    def fake_reparse_lstat(path: os.PathLike[str] | str) -> os.stat_result | types.SimpleNamespace:
        if Path(path).name == "target.py":
            return types.SimpleNamespace(
                st_mode=stat.S_IFREG | 0o644,
                st_nlink=1,
                st_size=6,
                st_reparse_tag=0xA000000C,
            )
        return original_lstat(path)

    monkeypatch.setattr(os, "lstat", fake_reparse_lstat)
    reparse_result = run_shortcut_debt(tmp_path, _config())
    assert reparse_result.status == "error"
    assert reparse_result.findings[0].rule == "shortcut-debt-error"


def test_shortcut_debt_handles_string_literals_multiline_and_multi_span_comments(
    tmp_path: Path,
) -> None:
    _init_repo(
        tmp_path,
        {
            "clean.py": (
                f'msg1 = "# {_TAG} inside double quotes"\n'
                f"msg2 = '// {_TAG} inside single quotes'\n"
                f'msg3 = "/* {_TAG} inside string */"\n'
            ),
            "multi.css": f"/* header\n * {_TAG} multiline missing trigger\n */\n",
            "dual.js": f"/* ok */ /* {_TAG} second block bad */\n",
            "after_block.py": f'x = "/* ok */"  # {_TAG} trailing bad\n',
            "tight_sql.sql": f"--{_TAG} sql tight comment\n",
        },
    )

    result = run_shortcut_debt(tmp_path, _config())

    assert result.status == "fail"
    assert [(f.path, f.line, f.rule) for f in result.findings] == [
        ("after_block.py", 1, "shortcut-no-trigger"),
        ("dual.js", 1, "shortcut-no-trigger"),
        ("multi.css", 2, "shortcut-no-trigger"),
        ("tight_sql.sql", 1, "shortcut-no-trigger"),
    ]
