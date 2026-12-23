"""Unit tests for vibe.gates.spec_freshness."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from vibe.core import CommandsConfig, GatesConfig, PathsConfig, RepoConfig, VibeConfig
from vibe.gates.spec_freshness import run_spec_freshness


def _init_git_repo(repo_root: Path) -> None:
    repo_root.mkdir(parents=True, exist_ok=True)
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


def _write_text(repo_root: Path, rel: str, content: str) -> Path:
    path = repo_root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\n")
    return path


def _commit_all(repo_root: Path, message: str, iso_timestamp: str = "2026-12-20T12:00:00Z") -> None:
    env = os.environ.copy()
    env["GIT_AUTHOR_DATE"] = iso_timestamp
    env["GIT_COMMITTER_DATE"] = iso_timestamp
    subprocess.run(["git", "add", "."], cwd=repo_root, shell=False, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", message],
        cwd=repo_root,
        shell=False,
        check=True,
        capture_output=True,
        env=env,
    )


def _make_config(
    *,
    specs_dir: str | None = "docs/specs",
    decisions_dir: str | None = "docs/decisions",
) -> VibeConfig:
    return VibeConfig(
        version=1,
        repo=RepoConfig(),
        paths=PathsConfig(specs_dir=specs_dir, decisions_dir=decisions_dir),
        gates=GatesConfig(),
        commands=CommandsConfig(),
    )


def test_spec_freshness_fresh_and_equal_date_and_decisions_dir(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    _write_text(tmp_path, "src/app.py", "def run_app() -> None:\n    pass\n")
    _write_text(
        tmp_path,
        "docs/specs/feature.md",
        "# Feature\n\nLast verified: 2026-12-20\n\n<!-- enforced: src/app.py::run_app -->\n",
    )
    _write_text(
        tmp_path,
        "docs/decisions/2026-12-20-adr.md",
        "# ADR\n\n- **Last verified:** 2026-12-25\n\n<!-- enforced: src/app.py::run_app -->\n",
    )
    _commit_all(tmp_path, "init", "2026-12-20T12:00:00Z")

    result = run_spec_freshness(tmp_path, _make_config())
    assert result.id == "spec-freshness"
    assert result.status == "pass"
    assert [(f.path, f.line, f.rule) for f in result.findings] == [
        ("docs/decisions/2026-12-20-adr.md", 5, "spec-fresh"),
        ("docs/specs/feature.md", 5, "spec-fresh"),
    ]
    assert all("FRESH:" in f.message for f in result.findings)


def test_spec_freshness_stale_when_commit_newer_than_verified(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    _write_text(tmp_path, "src/app.py", "def run_app() -> None:\n    pass\n")
    _write_text(
        tmp_path,
        "docs/specs/feature.md",
        "# Feature\n\n**Last verified:** 2026-12-19\n\n<!-- enforced: src/app.py::run_app -->\n",
    )
    _commit_all(tmp_path, "update", "2026-12-21T12:00:00Z")

    result = run_spec_freshness(tmp_path, _make_config())
    assert result.status == "fail"
    assert [(f.path, f.line, f.rule) for f in result.findings] == [
        ("docs/specs/feature.md", 5, "spec-stale"),
    ]
    assert "STALE:" in result.findings[0].message


def test_spec_freshness_orphaned_missing_file_dir_and_symbol(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    _write_text(tmp_path, "src/app.py", "def run_app_extended() -> None:\n    pass\n")
    _write_text(
        tmp_path,
        "docs/specs/orphan.md",
        "# Orphan\n\n"
        "Last verified: 2026-12-25\n\n"
        "<!-- enforced: src/missing.py::run_app -->\n"
        "<!-- enforced: src::run_app -->\n"
        "<!-- enforced: src/app.py::run_app -->\n",
    )
    _commit_all(tmp_path, "init", "2026-12-20T12:00:00Z")

    result = run_spec_freshness(tmp_path, _make_config())
    assert result.status == "fail"
    assert [(f.path, f.line, f.rule) for f in result.findings] == [
        ("docs/specs/orphan.md", 5, "spec-orphaned"),
        ("docs/specs/orphan.md", 6, "spec-orphaned"),
        ("docs/specs/orphan.md", 7, "spec-orphaned"),
    ]


def test_spec_freshness_unverified_on_shallow_dirty_staged_untracked_and_missing_date(
    tmp_path: Path,
) -> None:
    origin = tmp_path / "origin"
    _init_git_repo(origin)
    _write_text(origin, "src/app.py", "def run_app() -> None:\n    return None\n")
    _write_text(
        origin,
        "docs/specs/a.md",
        "# A\n\nLast verified: 2026-12-01\n\n<!-- enforced: src/app.py::run_app -->\n",
    )
    _commit_all(origin, "first", "2026-12-10T12:00:00Z")
    _write_text(origin, "src/app.py", "def run_app() -> int:\n    return 1\n")
    _commit_all(origin, "second", "2026-12-20T12:00:00Z")

    shallow = tmp_path / "shallow"
    subprocess.run(
        ["git", "clone", "--depth", "1", origin.as_uri(), str(shallow)],
        shell=False,
        check=True,
        capture_output=True,
    )
    shallow_res = run_spec_freshness(shallow, _make_config())
    assert shallow_res.status == "skip"
    assert [f.rule for f in shallow_res.findings] == ["spec-unverified"]
    assert "shallow" in shallow_res.findings[0].message

    dirty = tmp_path / "dirty"
    _init_git_repo(dirty)
    _write_text(dirty, "src/clean.py", "def clean_fn() -> None:\n    pass\n")
    _write_text(dirty, "src/dirty.py", "def dirty_fn() -> None:\n    pass\n")
    _write_text(dirty, "src/staged.py", "def staged_fn() -> None:\n    pass\n")
    _write_text(
        dirty,
        "docs/specs/states.md",
        "# States\n\n"
        "Last verified: 2026-12-01\n\n"
        "<!-- enforced: src/clean.py::clean_fn -->\n"
        "<!-- enforced: src/dirty.py::dirty_fn -->\n"
        "<!-- enforced: src/staged.py::staged_fn -->\n"
        "<!-- enforced: src/untracked.py::new_fn -->\n",
    )
    _write_text(
        dirty,
        "docs/specs/no_date.md",
        "# No Date\n\n<!-- enforced: src/clean.py::clean_fn -->\n",
    )
    _commit_all(dirty, "base", "2026-12-01T12:00:00Z")

    _write_text(dirty, "src/dirty.py", "def dirty_fn() -> int:\n    return 2\n")
    _write_text(dirty, "src/staged.py", "def staged_fn() -> int:\n    return 3\n")
    subprocess.run(
        ["git", "add", "src/staged.py"],
        cwd=dirty,
        shell=False,
        check=True,
        capture_output=True,
    )
    _write_text(dirty, "src/untracked.py", "def new_fn() -> None:\n    pass\n")

    dirty_res = run_spec_freshness(dirty, _make_config())
    assert dirty_res.status == "skip"
    by_key = {(f.path, f.line): f.rule for f in dirty_res.findings}
    assert by_key == {
        ("docs/specs/no_date.md", 3): "spec-unverified",
        ("docs/specs/states.md", 5): "spec-fresh",
        ("docs/specs/states.md", 6): "spec-unverified",
        ("docs/specs/states.md", 7): "spec-unverified",
        ("docs/specs/states.md", 8): "spec-unverified",
    }

    # Verify non-stale dirty/untracked/missing-date alone returns skip (exit 0 equivalent),
    # and STALE alongside UNVERIFIED escalates gate status to fail.
    only_unverified = tmp_path / "only_unverified"
    _init_git_repo(only_unverified)
    _write_text(only_unverified, "src/u.py", "def u_fn() -> None:\n    pass\n")
    _write_text(
        only_unverified,
        "docs/specs/u.md",
        "# U\n\nLast verified: 2026-12-01\n\n<!-- enforced: src/u.py::u_fn -->\n",
    )
    only_res = run_spec_freshness(only_unverified, _make_config())
    assert only_res.status == "skip"
    assert [f.rule for f in only_res.findings] == ["spec-unverified"]

    mixed = tmp_path / "mixed"
    _init_git_repo(mixed)
    _write_text(mixed, "src/s.py", "def s_fn() -> None:\n    pass\n")
    _write_text(
        mixed,
        "docs/specs/m.md",
        "# M\n\n"
        "Last verified: 2026-12-01\n\n"
        "<!-- enforced: src/s.py::s_fn -->\n"
        "<!-- enforced: src/untracked.py::u_fn -->\n",
    )
    _commit_all(mixed, "init", "2026-12-20T12:00:00Z")
    _write_text(mixed, "src/untracked.py", "def u_fn() -> None:\n    pass\n")
    mixed_res = run_spec_freshness(mixed, _make_config())
    assert mixed_res.status == "fail"
    assert [(f.line, f.rule) for f in mixed_res.findings] == [
        (5, "spec-stale"),
        (6, "spec-unverified"),
    ]


def test_spec_freshness_unknown_on_unsafe_paths_malformed_markers_and_invalid_dates(
    tmp_path: Path,
) -> None:
    _init_git_repo(tmp_path)
    _write_text(tmp_path, "src/app.py", "def ok() -> None:\n    pass\n")
    _write_text(
        tmp_path,
        "docs/specs/bad.md",
        "# Bad\n\n"
        "Last verified: 2026-99-99\n"
        "Last verified: 2026-02-30\n"
        "Last verified: \n"
        "<!-- enforced: ../x::y -->\n"
        "<!-- enforced: C:foo::bar -->\n"
        "<!-- enforced: src\\app.py::ok -->\n"
        "<!-- enforced: /src/app.py::ok -->\n"
        "<!-- enforced: src/app.py/::ok -->\n"
        "<!-- enforced: .::ok -->\n"
        "<!-- enforced: src/app.py\x00::ok -->\n"
        "<!-- enforced: no_separator -->\n"
        "<!-- enforced: a::b::c -->\n"
        "<!-- enforced: src/app.py:: -->\n"
        "<!-- enforced: ::ok -->\n"
        "<!-- enforced: src/app.py::123bad -->\n"
        "<!-- enforced: src/app.py::ok -->\n",
    )
    _commit_all(tmp_path, "init", "2026-12-20T12:00:00Z")

    result = run_spec_freshness(tmp_path, _make_config())
    assert result.status == "fail"
    assert len(result.findings) == 15
    assert all(f.rule == "spec-unknown" for f in result.findings)
    assert [f.line for f in result.findings] == list(range(3, 18))


def test_spec_freshness_strips_fences_inline_code_and_skips_templates_and_empty_dirs(
    tmp_path: Path,
) -> None:
    _init_git_repo(tmp_path)
    _write_text(tmp_path, "src/app.py", "def ok() -> None:\n    pass\n")
    _write_text(
        tmp_path,
        "docs/specs/_template.md",
        "# Template\n\nLast verified: 2026-99-99\n\n<!-- enforced: ../escape::bad -->\n",
    )
    _write_text(
        tmp_path,
        "docs/specs/no_markers.md",
        "# No markers\n\nLast verified: 2026-99-99\n\nJust prose.\n",
    )
    _write_text(
        tmp_path,
        "docs/specs/fenced.md",
        "# Fenced\n\n"
        "Last verified: 2026-12-25\n\n"
        "Inline `<!-- enforced: missing.py::nope -->` and ``<!-- enforced: a::b -->``.\n"
        "Inline `Last verified: 2026-99-99`.\n\n"
        "````md\n"
        "```\n"
        "<!-- enforced: missing_fence.py::nope -->\n"
        "Last verified: 2026-99-99\n"
        "```\n"
        "````\n\n"
        "~~~md\n"
        "<!-- enforced: missing_tilde.py::nope -->\n"
        "~~~\n\n"
        "- list item\n\n"
        "    ```md\n"
        "    <!-- enforced: missing_list.py::nope -->\n"
        "    ```\n\n"
        "<!-- enforced: src/app.py::ok -->\n",
    )
    _commit_all(tmp_path, "init", "2026-12-20T12:00:00Z")

    result = run_spec_freshness(tmp_path, _make_config())
    assert result.status == "pass"
    assert [(f.path, f.line, f.rule) for f in result.findings] == [
        ("docs/specs/fenced.md", 25, "spec-fresh"),
    ]

    empty_cfg = _make_config(specs_dir="", decisions_dir=None)
    assert run_spec_freshness(tmp_path, empty_cfg).status == "pass"
    assert run_spec_freshness(tmp_path, empty_cfg).findings == ()

    absent_cfg = _make_config(specs_dir="does/not/exist", decisions_dir="also/missing")
    assert run_spec_freshness(tmp_path, absent_cfg).status == "pass"
    assert run_spec_freshness(tmp_path, absent_cfg).findings == ()


def test_spec_freshness_handles_indented_fence_close_literal_pathspec_and_redos(
    tmp_path: Path,
) -> None:
    _init_git_repo(tmp_path)
    _write_text(tmp_path, "src/routes/[id]/page.py", "def render() -> None:\n    pass\n")
    _write_text(
        tmp_path,
        "docs/specs/edge.md",
        "# Edge\n\n"
        "Last verified: 2026-12-25\n\n"
        "  ```md\n"
        "  <!-- enforced: ignored.py::nope -->\n"
        "```\n"
        "<!-- enforced: src/routes/[id]/page.py::render -->\n"
        + ("<!-- enforced: " + (" " * 4000) + "\n"),
    )
    _commit_all(tmp_path, "init", "2026-12-20T12:00:00Z")

    result = run_spec_freshness(tmp_path, _make_config())
    assert result.status == "pass"
    assert [(f.path, f.line, f.rule) for f in result.findings] == [
        ("docs/specs/edge.md", 8, "spec-fresh"),
    ]


def test_spec_freshness_supports_multi_language_symbols(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    _write_text(
        tmp_path,
        "src/mod.py",
        "PY_CONST = 1\n"
        "TYPED_CONST: int = 2\n"
        "def py_fn() -> None:\n    pass\n"
        "async def py_async() -> None:\n    pass\n"
        "class PyClass:\n    pass\n",
    )
    _write_text(
        tmp_path,
        "src/mod.ts",
        "export async function tsFn() {}\n"
        "export const tsConst = 1;\n"
        "let tsLet = 2;\n"
        "var tsVar = 3;\n"
        "export interface TsIface {}\n"
        "export type TsType = string;\n"
        "export class TsClass {}\n"
        "export enum TsEnum { A }\n",
    )
    _write_text(
        tmp_path,
        "src/mod.go",
        "package p\n"
        "func GoFn() {}\n"
        "func (s *Svc) GoMethod() {}\n"
        "type GoType struct{}\n"
        "const GoConst = 1\n"
        "var GoVar = 2\n",
    )
    _write_text(
        tmp_path,
        "src/mod.rs",
        "pub fn rs_fn() {}\n"
        "pub const fn rs_const_fn() -> u32 { 1 }\n"
        "pub struct RsStruct {}\n"
        "pub enum RsEnum { A }\n"
        "pub trait RsTrait {}\n"
        "pub type RsType = u32;\n"
        "pub const RS_CONST: u32 = 1;\n"
        "pub static RS_STATIC: u32 = 2;\n",
    )
    markers = [
        "src/mod.py::PY_CONST",
        "src/mod.py::TYPED_CONST",
        "src/mod.py::py_fn",
        "src/mod.py::py_async",
        "src/mod.py::PyClass",
        "src/mod.ts::tsFn",
        "src/mod.ts::tsConst",
        "src/mod.ts::tsLet",
        "src/mod.ts::tsVar",
        "src/mod.ts::TsIface",
        "src/mod.ts::TsType",
        "src/mod.ts::TsClass",
        "src/mod.ts::TsEnum",
        "src/mod.go::GoFn",
        "src/mod.go::GoMethod",
        "src/mod.go::GoType",
        "src/mod.go::GoConst",
        "src/mod.go::GoVar",
        "src/mod.rs::rs_fn",
        "src/mod.rs::rs_const_fn",
        "src/mod.rs::RsStruct",
        "src/mod.rs::RsEnum",
        "src/mod.rs::RsTrait",
        "src/mod.rs::RsType",
        "src/mod.rs::RS_CONST",
        "src/mod.rs::RS_STATIC",
    ]
    body = "# Multi\n\nLast verified: 2026-12-25\n\n" + "\n".join(
        f"<!-- enforced: {m} -->" for m in markers
    )
    _write_text(tmp_path, "docs/specs/multi.md", body + "\n")
    _commit_all(tmp_path, "multi", "2026-12-20T12:00:00Z")

    result = run_spec_freshness(tmp_path, _make_config())
    assert result.status == "pass"
    assert len(result.findings) == len(markers)
    assert all(f.rule == "spec-fresh" for f in result.findings)


def test_spec_freshness_errors_on_non_git_symlink_hardlink_and_invalid_encoding(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    non_git = tmp_path / "non_git"
    non_git.mkdir()
    res_non_git = run_spec_freshness(non_git, _make_config())
    assert res_non_git.status == "error"
    assert res_non_git.findings[0].rule == "spec-freshness-error"

    bad_utf8_doc = tmp_path / "bad_utf8_doc"
    _init_git_repo(bad_utf8_doc)
    doc_dir = bad_utf8_doc / "docs/specs"
    doc_dir.mkdir(parents=True)
    (doc_dir / "bad.md").write_bytes(b"\x80\x81\xff")
    res_utf8_doc = run_spec_freshness(bad_utf8_doc, _make_config())
    assert res_utf8_doc.status == "error"
    assert "UTF-8" in res_utf8_doc.findings[0].message

    bad_utf16_target = tmp_path / "bad_utf16_target"
    _init_git_repo(bad_utf16_target)
    src_dir = bad_utf16_target / "src"
    src_dir.mkdir(parents=True)
    (src_dir / "mod.py").write_bytes("def ok(): pass\n".encode("utf-16"))
    _write_text(
        bad_utf16_target,
        "docs/specs/s.md",
        "# S\n\nLast verified: 2026-12-25\n\n<!-- enforced: src/mod.py::ok -->\n",
    )
    res_utf16 = run_spec_freshness(bad_utf16_target, _make_config())
    assert res_utf16.status == "error"
    assert "UTF-16" in res_utf16.findings[0].message

    hardlink_doc_repo = tmp_path / "hardlink_doc"
    _init_git_repo(hardlink_doc_repo)
    original_doc = _write_text(
        hardlink_doc_repo,
        "docs/specs/orig.md",
        "# Orig\n",
    )
    os.link(original_doc, hardlink_doc_repo / "docs/specs/linked.md")
    res_hl_doc = run_spec_freshness(hardlink_doc_repo, _make_config())
    assert res_hl_doc.status == "error"
    assert "Hardlink" in res_hl_doc.findings[0].message

    hardlink_target_repo = tmp_path / "hardlink_target"
    _init_git_repo(hardlink_target_repo)
    original_target = _write_text(
        hardlink_target_repo,
        "src/orig.py",
        "def ok() -> None:\n    pass\n",
    )
    os.link(original_target, hardlink_target_repo / "src/linked.py")
    _write_text(
        hardlink_target_repo,
        "docs/specs/s.md",
        "# S\n\nLast verified: 2026-12-25\n\n<!-- enforced: src/linked.py::ok -->\n",
    )
    res_hl_target = run_spec_freshness(hardlink_target_repo, _make_config())
    assert res_hl_target.status == "error"
    assert "Hardlink" in res_hl_target.findings[0].message

    sym_doc_repo = tmp_path / "sym_doc"
    _init_git_repo(sym_doc_repo)
    sym_doc = _write_text(sym_doc_repo, "docs/specs/sym.md", "# Sym\n")
    real_is_symlink = Path.is_symlink

    def fake_doc_is_symlink(self: Path) -> bool:
        if self.name == sym_doc.name:
            return True
        return real_is_symlink(self)

    monkeypatch.setattr(Path, "is_symlink", fake_doc_is_symlink)
    res_sym_doc = run_spec_freshness(sym_doc_repo, _make_config())
    assert res_sym_doc.status == "error"
    assert "Symlink" in res_sym_doc.findings[0].message

    monkeypatch.setattr(Path, "is_symlink", real_is_symlink)
    sym_target_repo = tmp_path / "sym_target"
    _init_git_repo(sym_target_repo)
    sym_target = _write_text(sym_target_repo, "src/sym.py", "def ok() -> None:\n    pass\n")
    _write_text(
        sym_target_repo,
        "docs/specs/s.md",
        "# S\n\nLast verified: 2026-12-25\n\n<!-- enforced: src/sym.py::ok -->\n",
    )

    def fake_target_is_symlink(self: Path) -> bool:
        if self.name == sym_target.name:
            return True
        return real_is_symlink(self)

    monkeypatch.setattr(Path, "is_symlink", fake_target_is_symlink)
    res_sym_target = run_spec_freshness(sym_target_repo, _make_config())
    assert res_sym_target.status == "error"
    assert "Symlink" in res_sym_target.findings[0].message
