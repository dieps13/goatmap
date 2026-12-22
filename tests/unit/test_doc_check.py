"""Unit tests for vibe.gates.doc_check."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from vibe.core import CommandsConfig, GatesConfig, PathsConfig, RepoConfig, VibeConfig
from vibe.gates.doc_check import run_doc_check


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
    path.write_text(content, encoding="utf-8")
    return path


def _make_config(
    *,
    router_max_lines: int = 200,
    router_max_bytes: int = 20_000,
    routers: tuple[str, ...] = ("AGENTS.md", "RULES.md", "INDEX.md", "docs/rfcs/README.md"),
    decisions_dir: str | None = "docs/decisions",
    specs_dir: str | None = "docs/specs",
    rfcs_dir: str | None = "docs/rfcs",
) -> VibeConfig:
    return VibeConfig(
        version=1,
        repo=RepoConfig(router_max_lines=router_max_lines, router_max_bytes=router_max_bytes),
        paths=PathsConfig(
            routers=routers,
            decisions_dir=decisions_dir,
            specs_dir=specs_dir,
            rfcs_dir=rfcs_dir,
        ),
        gates=GatesConfig(),
        commands=CommandsConfig(),
    )


def test_doc_check_passes_valid_repo_and_exemptions(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    _write_text(
        tmp_path,
        "AGENTS.md",
        "# Agents\n\n"
        "- [External](https://example.com/a)\n"
        "- [Plain](http://example.com)\n"
        "- [Mail](mailto:test@example.com)\n"
        "- [Tel](tel:+1234567890)\n"
        "- [Data](data:text/plain;base64,SGVsbG8=)\n"
        "- [Guide](<docs/my guide.md> \"Guide title\")\n"
        "- [Encoded](docs/my%20guide.md#section-1)\n"
        "- [Promoted](docs/rfcs/promoted/2026-12-20-done.md)\n"
        "- [Inline]`[broken](missing.md)` and ``[bad](nope.md#x)``\n\n"
        "````markdown\n"
        "[broken](missing-in-fence.md#nope)\n"
        "```\nstill fenced\n```\n"
        "````\n\n"
        "~~~md\n"
        "[broken](missing-tilde.md)\n"
        "~~~\n",
    )
    _write_text(
        tmp_path,
        "docs/my guide.md",
        "# Guide\n\n"
        "## Section\n\n"
        "## Section\n\n"
        "## `Code` [Link](https://example.com) *Title*\n\n"
        "See [dup](#section-1) and [styled](#code-link-title).\n",
    )
    _write_text(
        tmp_path,
        "docs/specs/_template.md",
        "# Template without required sections\n",
    )
    _write_text(
        tmp_path,
        "docs/specs/feature.md",
        "# Feature\n\n## Scope\n\nDetails.\n\n## Acceptance Criteria\n\n- [x] Works.\n",
    )
    _write_text(
        tmp_path,
        "docs/decisions/_template.md",
        "# ADR Template\n",
    )
    _write_text(
        tmp_path,
        "docs/decisions/2026-12-20-choice.md",
        "# ADR\n\n## Decision\n\nKeep it minimal.\n",
    )
    _write_text(
        tmp_path,
        "docs/rfcs/README.md",
        "# RFCs\n\nIndex only.\n",
    )
    _write_text(
        tmp_path,
        "docs/rfcs/_template.md",
        "# Template\n\n- **Status:** Draft\n",
    )
    long_rfc = "# Long RFC\n\n" + "\n".join(f"Line {idx}" for idx in range(260)) + "\n"
    long_rfc += "```md\n- **Status:** Draft\n```\n"
    _write_text(tmp_path, "docs/rfcs/promoted/2026-12-20-done.md", long_rfc)

    result = run_doc_check(tmp_path, _make_config())
    assert result.id == "doc-check"
    assert result.status == "pass"
    assert result.findings == ()


def test_doc_check_passes_repo_without_docs(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    _write_text(tmp_path, "README.md", "# Minimal Repo\n\nNo docs directory.\n")

    disabled_cfg = _make_config(decisions_dir=None, specs_dir=None, rfcs_dir=None)
    assert run_doc_check(tmp_path, disabled_cfg).status == "pass"
    assert run_doc_check(tmp_path, _make_config()).status == "pass"


def test_doc_check_fails_broken_links_and_anchors(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    _write_text(
        tmp_path,
        "README.md",
        "# Root\n\n"
        "Line 3 [missing](docs/missing.md)\n"
        "Line 4 [escape](../../outside.md)\n"
        "Line 5 [self-bad](#nope)\n"
        "Line 6 [cross-bad](docs/note.md#absent)\n"
        "Line 7 [nul](bad%00path.md)\n",
    )
    _write_text(tmp_path, "docs/note.md", "# Note\n\n## Exists\n")

    result = run_doc_check(tmp_path, _make_config())
    assert result.status == "fail"
    summary = [(f.path, f.line, f.rule) for f in result.findings]
    assert summary == [
        ("README.md", 3, "broken-link"),
        ("README.md", 4, "broken-link"),
        ("README.md", 5, "broken-anchor"),
        ("README.md", 6, "broken-anchor"),
        ("README.md", 7, "broken-link"),
    ]


def test_doc_check_fails_router_budgets(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    _write_text(tmp_path, "AGENTS.md", "\n".join(f"word {idx}" for idx in range(5)) + "\n")

    result = run_doc_check(
        tmp_path,
        _make_config(router_max_lines=3, router_max_bytes=10),
    )
    assert result.status == "fail"
    rules = [(f.path, f.rule) for f in result.findings]
    assert rules == [
        ("AGENTS.md", "router-max-lines"),
        ("AGENTS.md", "router-max-bytes"),
    ]


def test_doc_check_fails_spec_adr_sections_and_rfc_hygiene(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    _write_text(
        tmp_path,
        "AGENTS.md",
        "# Agents\n\nSee [open](docs/rfcs/open/proposal.md).\n",
    )
    _write_text(
        tmp_path,
        "docs/specs/bad-spec.md",
        "# Bad Spec\n\n## Details\n",
    )
    _write_text(
        tmp_path,
        "docs/decisions/2026-12-20-bad.md",
        "# Bad ADR\n\nSee [rfc](../rfcs/open/proposal.md).\n",
    )
    _write_text(
        tmp_path,
        "docs/decisions/nested/ignored.md",
        "# Nested file is not a direct ADR\n",
    )
    _write_text(
        tmp_path,
        "docs/specs/links-open.md",
        "# Spec\n\n## Scope\n\nSee [rfc](../rfcs/open/).\n\n## Acceptance Criteria\n\n- [ ] Ok\n",
    )
    _write_text(
        tmp_path,
        "docs/rfcs/open/proposal.md",
        "# Proposal\n\n```md\nignored\n```\n\n- **status:** Draft\n",
    )

    result = run_doc_check(tmp_path, _make_config())
    assert result.status == "fail"
    summary = [(f.path, f.line, f.rule) for f in result.findings]
    assert ("AGENTS.md", 3, "normative-rfc-link") in summary
    assert ("docs/decisions/2026-12-20-bad.md", 3, "normative-rfc-link") in summary
    assert ("docs/decisions/2026-12-20-bad.md", None, "adr-missing-section") in summary
    assert ("docs/specs/bad-spec.md", None, "spec-missing-section") in summary
    assert ("docs/specs/links-open.md", 5, "normative-rfc-link") in summary
    assert ("docs/rfcs/open/proposal.md", 7, "rfc-status-line") in summary
    assert not any(path == "docs/decisions/nested/ignored.md" for path, _, _ in summary)
    spec_missing = [
        f
        for f in result.findings
        if f.path == "docs/specs/bad-spec.md" and f.rule == "spec-missing-section"
    ]
    assert len(spec_missing) == 2


def test_doc_check_errors_on_utf16_invalid_utf8_symlink_and_non_git(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    non_git = tmp_path / "non_git"
    non_git.mkdir()
    res_non_git = run_doc_check(non_git, _make_config())
    assert res_non_git.status == "error"
    assert res_non_git.findings[0].rule == "doc-check-error"

    utf16_repo = tmp_path / "utf16"
    _init_git_repo(utf16_repo)
    (utf16_repo / "bad.md").write_bytes("# Title\n".encode("utf-16"))
    res_utf16 = run_doc_check(utf16_repo, _make_config())
    assert res_utf16.status == "error"
    assert "UTF-16" in res_utf16.findings[0].message

    bad_utf8_repo = tmp_path / "bad_utf8"
    _init_git_repo(bad_utf8_repo)
    (bad_utf8_repo / "bad.md").write_bytes(b"\x80\x81\xff")
    res_bad_utf8 = run_doc_check(bad_utf8_repo, _make_config())
    assert res_bad_utf8.status == "error"
    assert "UTF-8" in res_bad_utf8.findings[0].message

    sym_repo = tmp_path / "symlink"
    _init_git_repo(sym_repo)
    symlink_md = _write_text(sym_repo, "linked.md", "# Linked\n")
    real_is_symlink = Path.is_symlink

    def fake_is_symlink(self: Path) -> bool:
        if self.name == symlink_md.name:
            return True
        return real_is_symlink(self)

    monkeypatch.setattr(Path, "is_symlink", fake_is_symlink)
    res_sym = run_doc_check(sym_repo, _make_config())
    assert res_sym.status == "error"
    assert "Symlink" in res_sym.findings[0].message


def test_doc_check_github_anchor_slug_preserves_underscores_and_double_hyphens(
    tmp_path: Path,
) -> None:
    _init_git_repo(tmp_path)
    _write_text(
        tmp_path,
        "README.md",
        (
            "# Guide\n\n"
            "[One](#foo_bar)\n"
            "[Two](#scope--goals)\n\n"
            "## foo_bar\n\n"
            "## Scope & Goals\n"
        ),
    )

    cfg = _make_config(decisions_dir=None, specs_dir=None, rfcs_dir=None)
    result = run_doc_check(tmp_path, cfg)

    assert result.status == "pass"
    assert result.findings == ()


def test_doc_check_ignores_list_indented_fences_and_html_comments(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    _write_text(
        tmp_path,
        "README.md",
        (
            "# Guide\n\n"
            "- item\n\n"
            "    ```md\n"
            "    [example](missing-in-list-fence.md)\n"
            "    ```\n\n"
            "Inline `<!-- not a comment -->` ok.\n\n"
            "<!-- [commented](missing-single.md) -->\n\n"
            "<!--\n"
            "[commented](missing-multi.md)\n"
            "-->\n"
        ),
    )

    cfg = _make_config(decisions_dir=None, specs_dir=None, rfcs_dir=None)
    result = run_doc_check(tmp_path, cfg)

    assert result.status == "pass"
    assert result.findings == ()


def test_doc_check_flags_unclosed_fenced_code_block(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    _write_text(
        tmp_path,
        "README.md",
        "# Guide\n\nIntro line\n\n```sh\necho hello\n",
    )

    cfg = _make_config(decisions_dir=None, specs_dir=None, rfcs_dir=None)
    result = run_doc_check(tmp_path, cfg)

    assert result.status == "fail"
    assert len(result.findings) == 1
    assert result.findings[0].path == "README.md"
    assert result.findings[0].line == 5
    assert result.findings[0].rule == "unclosed-fence"


def test_doc_check_handles_short_comments_fences_in_comments_and_tabs(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    _write_text(
        tmp_path,
        "README.md",
        (
            "# Guide\n\n"
            "- tab item\n\n"
            "\t```md\n"
            "\t[ignored](missing-tab.md)\n"
            "\t```\n\n"
            "<!--> [after-short-1](missing-1.md)\n"
            "<!---> [after-short-2](missing-2.md)\n"
            "<!--\n"
            "```sh\n"
            "echo ignored\n"
            "-->\n"
            "[after-comment](missing-3.md)\n"
        ),
    )

    cfg = _make_config(decisions_dir=None, specs_dir=None, rfcs_dir=None)
    result = run_doc_check(tmp_path, cfg)

    assert result.status == "fail"
    assert all(f.rule != "unclosed-fence" for f in result.findings)
    messages = "\n".join(f.message for f in result.findings)
    assert "missing-tab.md" not in messages
    assert "missing-1.md" in messages
    assert "missing-2.md" in messages
    assert "missing-3.md" in messages
