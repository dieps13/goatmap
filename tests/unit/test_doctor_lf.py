"""Unit tests for `vibe doctor` line-endings check."""

import json
import os
import subprocess
from pathlib import Path
from typing import Any

import pytest

from vibe.cli import main
from vibe.core import CONFIG_FILENAME, MANIFEST_FILENAME, STATE_DIR, sha256_file


def _git_init(repo_dir: Path, *, autocrlf: str = "false") -> None:
    subprocess.run(["git", "init"], cwd=repo_dir, shell=False, check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "--local", "core.autocrlf", autocrlf],
        cwd=repo_dir,
        shell=False,
        check=True,
        capture_output=True,
    )


def _create_valid_repo(repo_dir: Path, *, autocrlf: str = "false") -> None:
    _git_init(repo_dir, autocrlf=autocrlf)
    agents = repo_dir / "AGENTS.md"
    agents.write_text("# Agents\n", encoding="utf-8", newline="\n")
    vibe_toml = repo_dir / CONFIG_FILENAME
    vibe_toml.write_text("version = 1\n", encoding="utf-8", newline="\n")
    state_dir = repo_dir / STATE_DIR
    state_dir.mkdir(exist_ok=True)
    manifest = {
        "schema_version": 1,
        "files": {
            "AGENTS.md": sha256_file(agents, root=repo_dir),
            CONFIG_FILENAME: sha256_file(vibe_toml, root=repo_dir),
        },
    }
    (state_dir / MANIFEST_FILENAME).write_text(json.dumps(manifest), encoding="utf-8", newline="\n")


def _run_doctor_json(
    repo_dir: Path,
    capsys: pytest.CaptureFixture[str],
) -> tuple[int, dict[str, Any]]:
    code = main(["doctor", "--json", "-C", str(repo_dir)])
    captured = capsys.readouterr()
    assert captured.err == ""
    payload = json.loads(captured.out.strip())
    gates = {gate["id"]: gate for gate in payload["gates"]}
    return code, gates["line-endings"]


def test_doctor_lf_hooks_and_autocrlf_false_pass(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _create_valid_repo(tmp_path, autocrlf="false")
    hooks_dir = tmp_path / ".githooks"
    hooks_dir.mkdir()
    (hooks_dir / "pre-commit").write_bytes(b"#!/usr/bin/env sh\nexit 0\n")
    (hooks_dir / "commit-msg").write_bytes(b"#!/usr/bin/env sh\nexit 0\n")

    code, gate = _run_doctor_json(tmp_path, capsys)
    assert code == 0
    assert gate["status"] == "pass"
    assert gate["findings"] == []


@pytest.mark.parametrize(
    "gitattributes_content",
    [
        "* text=auto eol=lf\n",
        ".githooks/* text eol=lf\n.vibe/* text eol=lf\n",
        "# comment\n\n.githooks/pre-commit text eol=LF\n.vibe/* text eol=lf\n",
    ],
)
def test_doctor_autocrlf_true_with_lf_pinning_passes(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    gitattributes_content: str,
) -> None:
    _create_valid_repo(tmp_path, autocrlf="true")
    (tmp_path / ".gitattributes").write_text(gitattributes_content, encoding="utf-8", newline="\n")

    code, gate = _run_doctor_json(tmp_path, capsys)
    assert code == 0
    assert gate["status"] == "pass"
    assert gate["findings"] == []


@pytest.mark.parametrize(
    "gitattributes_content",
    [
        None,
        ".githooks/* text eol=lf\n",
        ".vibe/* text eol=lf\n",
        "# * text eol=lf\n*.py text eol=lf\n",
    ],
)
def test_doctor_autocrlf_true_without_full_lf_pinning_warns_advisory(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    gitattributes_content: str | None,
) -> None:
    _create_valid_repo(tmp_path, autocrlf="true")
    if gitattributes_content is not None:
        (tmp_path / ".gitattributes").write_text(
            gitattributes_content,
            encoding="utf-8",
            newline="\n",
        )

    code, gate = _run_doctor_json(tmp_path, capsys)
    assert code == 0
    assert gate["status"] == "skip"
    findings: list[dict[str, Any]] = gate["findings"]
    assert len(findings) == 1
    assert findings[0]["rule"] == "autocrlf-lf-advisory"
    assert findings[0]["path"] == ".gitattributes"


@pytest.mark.parametrize(
    "hook_names",
    [
        (".githooks/pre-commit",),
        (".githooks/commit-msg",),
        (".githooks/pre-commit", ".githooks/commit-msg"),
    ],
)
def test_doctor_crlf_in_hooks_fails_with_exit_one(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    hook_names: tuple[str, ...],
) -> None:
    _create_valid_repo(tmp_path, autocrlf="true")
    hooks_dir = tmp_path / ".githooks"
    hooks_dir.mkdir()
    for rel in hook_names:
        (tmp_path / rel).write_bytes(b"#!/usr/bin/env sh\r\nexit 0\r\n")

    code, gate = _run_doctor_json(tmp_path, capsys)
    assert code == 1
    assert gate["status"] == "fail"
    findings: list[dict[str, Any]] = gate["findings"]
    assert [f["rule"] for f in findings] == ["hook-crlf"] * len(hook_names)
    assert [f["path"] for f in findings] == list(hook_names)


def test_doctor_line_endings_refuses_hardlink_hook(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _create_valid_repo(tmp_path, autocrlf="false")
    hooks_dir = tmp_path / ".githooks"
    hooks_dir.mkdir()
    hook = hooks_dir / "pre-commit"
    hook.write_bytes(b"#!/usr/bin/env sh\nexit 0\n")
    link_copy = tmp_path / "hook_hardlink"
    os.link(hook, link_copy)
    try:
        code, gate = _run_doctor_json(tmp_path, capsys)
    finally:
        link_copy.unlink(missing_ok=True)

    assert code == 2
    assert gate["status"] == "error"
    findings: list[dict[str, Any]] = gate["findings"]
    assert findings[0]["rule"] == "line-endings-safety"
    assert findings[0]["path"] == ".githooks/pre-commit"


def test_doctor_line_endings_refuses_hardlink_gitattributes(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _create_valid_repo(tmp_path, autocrlf="true")
    attrs = tmp_path / ".gitattributes"
    attrs.write_text("* text=auto eol=lf\n", encoding="utf-8", newline="\n")
    link_copy = tmp_path / "attrs_hardlink"
    os.link(attrs, link_copy)
    try:
        code, gate = _run_doctor_json(tmp_path, capsys)
    finally:
        link_copy.unlink(missing_ok=True)

    assert code == 2
    assert gate["status"] == "error"
    findings: list[dict[str, Any]] = gate["findings"]
    assert findings[0]["rule"] == "line-endings-safety"
    assert findings[0]["path"] == ".gitattributes"


@pytest.mark.parametrize("target_rel", [".githooks/pre-commit", ".gitattributes"])
def test_doctor_line_endings_refuses_symlink(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    target_rel: str,
) -> None:
    _create_valid_repo(tmp_path, autocrlf="true")
    target = tmp_path / target_rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("* text=auto eol=lf\n", encoding="utf-8", newline="\n")

    real_is_symlink = Path.is_symlink

    def fake_is_symlink(self: Path) -> bool:
        if self.name == target.name:
            return True
        return real_is_symlink(self)

    monkeypatch.setattr(Path, "is_symlink", fake_is_symlink)
    code, gate = _run_doctor_json(tmp_path, capsys)
    assert code == 2
    assert gate["status"] == "error"
    findings: list[dict[str, Any]] = gate["findings"]
    assert findings[0]["rule"] == "line-endings-safety"
    assert findings[0]["path"] == target_rel


def test_doctor_line_endings_refuses_directory_at_hook_path(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _create_valid_repo(tmp_path, autocrlf="false")
    (tmp_path / ".githooks" / "pre-commit").mkdir(parents=True)

    code, gate = _run_doctor_json(tmp_path, capsys)
    assert code == 2
    assert gate["status"] == "error"
    findings: list[dict[str, Any]] = gate["findings"]
    assert findings[0]["rule"] == "line-endings-safety"
    assert findings[0]["path"] == ".githooks/pre-commit"


def test_doctor_autocrlf_true_accepts_bom_gitattributes(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _create_valid_repo(tmp_path, autocrlf="true")
    (tmp_path / ".gitattributes").write_bytes(b"\xef\xbb\xbf* text=auto eol=lf\n")

    code, gate = _run_doctor_json(tmp_path, capsys)
    assert code == 0
    assert gate["status"] == "pass"


@pytest.mark.parametrize(
    "gitattributes_content",
    [
        "* text=auto eol=lf\n.githooks/* eol=crlf\n",
        ".githooks/* text eol=lf\n.vibe/* text eol=lf\n.githooks/* binary\n",
        ".githooks/* text eol=lf\n.vibe/* text eol=lf\n.vibe/* -text\n",
        "* text=auto eol=lf\n.vibe/* !eol\n",
    ],
)
def test_doctor_autocrlf_true_detects_later_override_or_negation(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    gitattributes_content: str,
) -> None:
    _create_valid_repo(tmp_path, autocrlf="true")
    (tmp_path / ".gitattributes").write_text(gitattributes_content, encoding="utf-8", newline="\n")

    code, gate = _run_doctor_json(tmp_path, capsys)
    assert code == 0
    assert gate["status"] == "skip"
    findings: list[dict[str, Any]] = gate["findings"]
    assert findings[0]["rule"] == "autocrlf-lf-advisory"


def test_doctor_autocrlf_true_requires_commit_msg_pinned_when_present(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _create_valid_repo(tmp_path, autocrlf="true")
    hooks = tmp_path / ".githooks"
    hooks.mkdir()
    (hooks / "pre-commit").write_bytes(b"#!/usr/bin/env sh\nexit 0\n")
    (hooks / "commit-msg").write_bytes(b"#!/usr/bin/env sh\nexit 0\n")
    (tmp_path / ".gitattributes").write_text(
        ".githooks/pre-commit text eol=lf\n.vibe/* text eol=lf\n",
        encoding="utf-8",
        newline="\n",
    )

    code, gate = _run_doctor_json(tmp_path, capsys)
    assert code == 0
    assert gate["status"] == "skip"
    assert gate["findings"][0]["rule"] == "autocrlf-lf-advisory"
