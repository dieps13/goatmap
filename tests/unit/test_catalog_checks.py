"""Unit tests for opt-in catalog standards and check scripts."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
CATALOG_CRAFT = REPO_ROOT / "catalog" / "craft"
CATALOG_CHECKS = REPO_ROOT / "catalog" / "checks"

EXPECTED_CRAFT = (
    "text-style.md",
    "naming.md",
    "debugging.md",
    "env-and-config.md",
    "commit.md",
    "testing.md",
    "review.md",
    "architecture.md",
    "writing.md",
    "decisions.md",
    "swarm.md",
    "definition-of-done.md",
    "security.md",
    "citations.md",
    "survey.md",
    "data-hygiene.md",
    "experiments.md",
    "notebooks.md",
)


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, shell=False, check=True, capture_output=True)


def _install_check(repo: Path, script_name: str) -> Path:
    dest = repo / "goat" / "gear" / script_name
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(CATALOG_CHECKS / script_name, dest)
    return dest


def _run_check(script: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(script)],
        cwd=script.parents[2],
        shell=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


def test_catalog_craft_are_ascii_zero_link_leaves() -> None:
    actual = sorted(path.name for path in CATALOG_CRAFT.glob("*.md"))
    assert actual == sorted(EXPECTED_CRAFT)
    for name in EXPECTED_CRAFT:
        text = (CATALOG_CRAFT / name).read_text(encoding="utf-8")
        assert text.isascii(), f"Non-ASCII in catalog/craft/{name}"
        assert "](" not in text, f"Markdown link found in catalog/craft/{name}"
        assert len(text.splitlines()) <= 30
        for heading in ("## When to Use", "## Standard", "## Verification"):
            assert heading in text, f"Missing '{heading}' in catalog/craft/{name}"


def test_catalog_floor_guard_pass_and_fail(tmp_path: Path) -> None:
    _git(tmp_path, "init")
    _git(tmp_path, "config", "user.email", "test@example.com")
    _git(tmp_path, "config", "user.name", "Test User")
    app = tmp_path / "src" / "app.py"
    app.parent.mkdir(parents=True)
    app.write_text("def ok() -> int:\n    return 1\n", encoding="utf-8")
    script = _install_check(tmp_path, "floor_guard.py")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-m", "chore: baseline")

    clean_proc = _run_check(script)
    assert clean_proc.returncode == 0

    sentinel = "SECRET_MARKER_VALUE"
    app.write_text(
        f"def ok() -> int:\n    x = '{sentinel}'  # noqa: F841\n    return 1\n",
        encoding="utf-8",
    )
    bad_proc = _run_check(script)
    assert bad_proc.returncode == 1
    assert "noqa-suppression" in bad_proc.stderr
    assert sentinel not in bad_proc.stderr
    assert sentinel not in bad_proc.stdout


def test_catalog_bib_citekey_parity_pass_and_fail(tmp_path: Path) -> None:
    script = _install_check(tmp_path, "bib_citekey_parity.py")
    assert _run_check(script).returncode == 0

    papers = tmp_path / "literature" / "findings"
    papers.mkdir(parents=True)
    (papers / "_template.md").write_text("# Template\n", encoding="utf-8")
    (papers / "smith2025rag.md").write_text("# Smith 2025\n", encoding="utf-8")
    assert _run_check(script).returncode == 1

    bib = tmp_path / "literature" / "sources.bib"
    bib.write_text("@article{smith2025rag,\n  title={Demo},\n  year={2025}\n}\n", "utf-8")
    assert _run_check(script).returncode == 0

    (papers / "missing2026foo.md").write_text("# Missing\n", encoding="utf-8")
    fail_proc = _run_check(script)
    assert fail_proc.returncode == 1
    assert "missing2026foo" in fail_proc.stdout


def test_catalog_ipynb_clean_pass_and_fail(tmp_path: Path) -> None:
    _git(tmp_path, "init")
    script = _install_check(tmp_path, "ipynb_clean.py")
    nb = tmp_path / "notebooks" / "01_eda.ipynb"
    nb.parent.mkdir(parents=True)
    empty_meta: dict[str, object] = {}
    empty_outputs: list[dict[str, object]] = []
    clean_payload: dict[str, object] = {
        "cells": [
            {
                "cell_type": "code",
                "execution_count": None,
                "metadata": empty_meta,
                "outputs": empty_outputs,
                "source": ["1 + 1\n"],
            }
        ],
        "metadata": empty_meta,
        "nbformat": 4,
        "nbformat_minor": 5,
    }
    nb.write_text(json.dumps(clean_payload), encoding="utf-8")
    assert _run_check(script).returncode == 0

    dirty_outputs: list[dict[str, object]] = [{"output_type": "execute_result"}]
    dirty_payload: dict[str, object] = {
        "cells": [
            {
                "cell_type": "code",
                "execution_count": 1,
                "metadata": empty_meta,
                "outputs": dirty_outputs,
                "source": ["1 + 1\n"],
            }
        ],
        "metadata": empty_meta,
        "nbformat": 4,
        "nbformat_minor": 5,
    }
    nb.write_text(json.dumps(dirty_payload), encoding="utf-8")
    bad_proc = _run_check(script)
    assert bad_proc.returncode == 1
    assert "notebooks/01_eda.ipynb:cell 1" in bad_proc.stderr


def test_catalog_one_way_src_boundary_pass_and_fail(tmp_path: Path) -> None:
    script = _install_check(tmp_path, "one_way_src_boundary.py")
    pkg = tmp_path / "src" / "pkg"
    pkg.mkdir(parents=True)
    (pkg / "core.py").write_text("import json\nVALUE = json.dumps({'a': 1})\n", "utf-8")
    assert _run_check(script).returncode == 0

    (pkg / "bad.py").write_text("from scripts import runner\n", encoding="utf-8")
    bad_proc = _run_check(script)
    assert bad_proc.returncode == 1
    assert "src/pkg/bad.py:1: forbidden import of 'scripts'" in bad_proc.stderr
