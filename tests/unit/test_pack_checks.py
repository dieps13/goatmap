"""Unit tests for opt-in pack standards and check scripts."""

import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import cast

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
PACKS_CRAFT = REPO_ROOT / "packs" / "craft"
PACKS_CHECKS = REPO_ROOT / "packs" / "checks"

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
    "stats-and-eval.md",
    "notebooks.md",
    "academic-writing.md",
)


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, shell=False, check=True, capture_output=True)


def _install_check(repo: Path, script_name: str) -> Path:
    dest = repo / "goat" / "gear" / script_name
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(PACKS_CHECKS / script_name, dest)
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


def test_packs_craft_are_ascii_zero_link_leaves() -> None:
    actual = sorted(path.name for path in PACKS_CRAFT.glob("*.md"))
    assert actual == sorted(EXPECTED_CRAFT)
    for name in EXPECTED_CRAFT:
        text = (PACKS_CRAFT / name).read_text(encoding="utf-8")
        assert text.isascii(), f"Non-ASCII in packs/craft/{name}"
        assert "](" not in text, f"Markdown link found in packs/craft/{name}"
        assert len(text.splitlines()) <= 30
        for heading in ("## When to Use", "## Standard", "## Verification"):
            assert heading in text, f"Missing '{heading}' in packs/craft/{name}"


def test_packs_floor_guard_pass_and_fail(tmp_path: Path) -> None:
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

    # Untracked new file with suppression must fail before git add.
    app.write_text("def ok() -> int:\n    return 1\n", encoding="utf-8")
    untracked = tmp_path / "src" / "new_mod.py"
    untracked.write_text(f"VAL = '{sentinel}'  # type: ignore\n", encoding="utf-8")
    ut_proc = _run_check(script)
    assert ut_proc.returncode == 1
    assert "src/new_mod.py:1: type-ignore-suppression" in ut_proc.stderr
    assert sentinel not in ut_proc.stderr
    untracked.unlink()


def test_packs_floor_guard_base_ref_pr_diff_and_invalid(tmp_path: Path) -> None:
    import os

    _git(tmp_path, "init", "-b", "main")
    _git(tmp_path, "config", "user.email", "test@example.com")
    _git(tmp_path, "config", "user.name", "Test User")
    app = tmp_path / "src" / "app.py"
    app.parent.mkdir(parents=True)
    app.write_text("def ok() -> int:\n    return 1\n", encoding="utf-8")
    script = _install_check(tmp_path, "floor_guard.py")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-m", "chore: baseline")

    # Feature branch commits a suppression; fails only when GOAT_BASE_REF=main is set.
    _git(tmp_path, "switch", "-c", "feat/noqa")
    app.write_text("def ok() -> int:\n    x = 1  # noqa: F841\n    return 1\n", "utf-8")
    _git(tmp_path, "add", "src/app.py")
    _git(tmp_path, "commit", "-m", "feat: add suppression")

    # Advance main with an unrelated suppression to confirm merge-base scoping.
    _git(tmp_path, "switch", "main")
    main_mod = tmp_path / "src" / "main_only.py"
    main_mod.write_text("Y = 1  # type: ignore\n", encoding="utf-8")
    _git(tmp_path, "add", "src/main_only.py")
    _git(tmp_path, "commit", "-m", "chore: main suppression")
    _git(tmp_path, "switch", "feat/noqa")

    def run_with_base(base_ref: str | None) -> subprocess.CompletedProcess[str]:
        env = dict(os.environ)
        env.pop("GOAT_BASE_REF", None)
        if base_ref is not None:
            env["GOAT_BASE_REF"] = base_ref
        return subprocess.run(
            [sys.executable, str(script)],
            cwd=tmp_path,
            env=env,
            shell=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )

    assert run_with_base(None).returncode == 0
    pr_fail = run_with_base("main")
    assert pr_fail.returncode == 1
    assert "src/app.py:2: noqa-suppression" in pr_fail.stderr
    assert "main_only.py" not in pr_fail.stderr
    assert run_with_base("--bad").returncode == 2
    assert run_with_base("missing-ref-xyz").returncode == 2


def test_packs_floor_guard_timeout_returns_exit_2(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    script = _install_check(tmp_path, "floor_guard.py")
    spec = importlib.util.spec_from_file_location("floor_guard_timeout", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    def raise_timeout(_args: list[str]) -> subprocess.CompletedProcess[str]:
        raise subprocess.TimeoutExpired(["git"], 15.0)

    monkeypatch.setattr(module, "_run_git", raise_timeout)
    assert module.main() == 2


def test_packs_bib_citekey_parity_pass_and_fail(tmp_path: Path) -> None:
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


def test_packs_ipynb_clean_pass_and_fail(tmp_path: Path) -> None:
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


def test_packs_one_way_src_boundary_pass_and_fail(tmp_path: Path) -> None:
    script = _install_check(tmp_path, "one_way_src_boundary.py")
    pkg = tmp_path / "src" / "pkg"
    pkg.mkdir(parents=True)
    (pkg / "core.py").write_text("import json\nVALUE = json.dumps({'a': 1})\n", "utf-8")
    assert _run_check(script).returncode == 0

    (pkg / "bad.py").write_text("from scripts import runner\n", encoding="utf-8")
    bad_proc = _run_check(script)
    assert bad_proc.returncode == 1
    assert "src/pkg/bad.py:1: forbidden import of 'scripts'" in bad_proc.stderr

    (pkg / "bad.py").write_text("import experiments.flight\n", encoding="utf-8")
    exp_proc = _run_check(script)
    assert exp_proc.returncode == 1
    assert "forbidden import of 'experiments'" in exp_proc.stderr

    (pkg / "bad.py").write_text("from labs import demo\n", encoding="utf-8")
    labs_proc = _run_check(script)
    assert labs_proc.returncode == 1
    assert "forbidden import of 'labs'" in labs_proc.stderr


def test_packs_no_emoji_pass_fail_and_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    script = _install_check(tmp_path, "no_emoji.py")
    (tmp_path / "vi.md").write_text(
        "# Note\nTi\u1ebfng Vi\u1ec7t 45\u00b0 \u2264 90\u00b0\n",
        encoding="utf-8",
    )
    assert _run_check(script).returncode == 0

    (tmp_path / "bad.md").write_text("# Bad \U0001f680\n", encoding="utf-8")
    bad_proc = _run_check(script)
    assert bad_proc.returncode == 1
    assert "bad.md:1: decorative icon or emoji not allowed" in bad_proc.stderr

    spec = importlib.util.spec_from_file_location("no_emoji_timeout", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    def raise_timeout(*_args: object, **_kwargs: object) -> subprocess.CompletedProcess[str]:
        raise subprocess.TimeoutExpired(["git"], 15.0)

    monkeypatch.setattr(subprocess, "run", raise_timeout)
    assert module.main() == 2


def test_packs_no_emoji_ascii_pass_fail_and_error(tmp_path: Path) -> None:
    script = _install_check(tmp_path, "no_emoji_ascii.py")
    assert _run_check(script).returncode == 2

    _git(tmp_path, "init")
    app = tmp_path / "src" / "app.py"
    app.parent.mkdir(parents=True)
    app.write_text("print('[PASS] ok')\n", encoding="utf-8")
    vi_doc = tmp_path / "website" / "vi" / "index.md"
    vi_doc.parent.mkdir(parents=True)
    vi_doc.write_text("Xin ch\u00e0o\n", encoding="utf-8")
    assert _run_check(script).returncode == 0

    sentinel = "HIDDEN_TOKEN_VALUE"
    app.write_text(f"MSG = '{sentinel} \u2705'\n", encoding="utf-8")
    bad_proc = _run_check(script)
    assert bad_proc.returncode == 1
    assert "src/app.py:1: non-ascii character U+2705" in bad_proc.stderr
    assert sentinel not in bad_proc.stderr
    assert sentinel not in bad_proc.stdout


def test_packs_no_local_paths_pass_fail_and_error(tmp_path: Path) -> None:
    script = _install_check(tmp_path, "no_local_paths.py")
    assert _run_check(script).returncode == 2

    _git(tmp_path, "init")
    cfg = tmp_path / "src" / "cfg.py"
    cfg.parent.mkdir(parents=True)
    cfg.write_text("DATA_DIR = 'data/raw'\n", encoding="utf-8")
    (tmp_path / "README.md").write_text("Example: C:\\Users\\alice\\demo\n", encoding="utf-8")
    fixture = tmp_path / "tests" / "test_x.py"
    fixture.parent.mkdir(parents=True)
    fixture.write_text("SAMPLE = '/Users/bob/demo'\n", encoding="utf-8")
    assert _run_check(script).returncode == 0

    cfg.write_text(
        "WIN = r'C:\\Users\\secretuser\\data'\nLIN = '/home/devuser/work'\n",
        encoding="utf-8",
    )
    bad_proc = _run_check(script)
    assert bad_proc.returncode == 1
    assert "src/cfg.py:1: windows-user-path" in bad_proc.stderr
    assert "src/cfg.py:2: linux-home-path" in bad_proc.stderr
    assert "secretuser" not in bad_proc.stderr
    assert "secretuser" not in bad_proc.stdout
    assert "devuser" not in bad_proc.stderr
    assert "devuser" not in bad_proc.stdout

    # Binary and non-UTF-8 config files must not crash with exit 2.
    cfg.write_text("DATA_DIR = 'data/raw'\n", encoding="utf-8")
    (tmp_path / "blob.cfg").write_bytes(b"\x00\xff\xfe/home/ignoreduser/x")
    (tmp_path / "latin.cfg").write_bytes(b"note = caf\xe9\n")
    assert _run_check(script).returncode == 0


def test_packs_archive_naming_pass_fail_and_error(tmp_path: Path) -> None:
    script = _install_check(tmp_path, "archive_naming.py")
    assert _run_check(script).returncode == 0

    findings = tmp_path / "literature" / "findings"
    findings.mkdir(parents=True)
    (findings / "_template.md").write_text("# Template\n", encoding="utf-8")
    (findings / "vaswani2017attention.md").write_text(
        "# Attention\n\n- **Archive:** `2017_Vaswani_Attention_Is_All_You_Need.pdf`\n",
        encoding="utf-8",
    )
    (findings / "survey2025none.md").write_text(
        "# Note\n\n- **Archive:** `none`\n",
        encoding="utf-8",
    )
    # Passes when archive/ is absent (gitignored on CI).
    assert _run_check(script).returncode == 0

    archive = tmp_path / "literature" / "archive"
    archive.mkdir(parents=True)
    (archive / "2017_Vaswani_Attention_Is_All_You_Need.pdf").write_bytes(b"%PDF-1.7\n")
    assert _run_check(script).returncode == 0

    (archive / "my paper.pdf").write_bytes(b"%PDF-1.7\n")
    (findings / "missing2025.md").write_text("# Missing field\n", encoding="utf-8")
    (findings / "link2025.md").write_text(
        "# Link field\n\n- **Archive:** [pdf](../archive/2017_Vaswani_Paper.pdf)\n",
        encoding="utf-8",
    )
    (findings / "badname2025.md").write_text(
        "# Bad name\n\n- **Archive:** `vaswani2017.pdf`\n",
        encoding="utf-8",
    )
    bad_proc = _run_check(script)
    assert bad_proc.returncode == 1
    assert "literature/archive/my paper.pdf" in bad_proc.stderr
    assert "literature/findings/missing2025.md" in bad_proc.stderr
    assert "literature/findings/link2025.md" in bad_proc.stderr
    assert "literature/findings/badname2025.md" in bad_proc.stderr

    # Corrupt UTF-8 bytes return exit 2.
    (findings / "corrupt2025.md").write_bytes(b"\xff\xfe")
    assert _run_check(script).returncode == 2

    # --local layout under goat/literature/ works cleanly when root literature/ is absent.
    local_repo = tmp_path / "local_repo"
    local_script = _install_check(local_repo, "archive_naming.py")
    local_findings = local_repo / "goat" / "literature" / "findings"
    local_findings.mkdir(parents=True)
    (local_findings / "doe2026demo.md").write_text(
        "# Demo\n\n- **Archive:** `2026_Doe_Demo_Paper.pdf`\n",
        encoding="utf-8",
    )
    local_archive = local_repo / "goat" / "literature" / "archive"
    local_archive.mkdir(parents=True)
    (local_archive / "2026_Doe_Demo_Paper.pdf").write_bytes(b"%PDF-1.7\n")
    assert _run_check(local_script).returncode == 0

    # Topic subfolders under literature/archive/<topic>/ pass; deeper nesting fails.
    sub_repo = tmp_path / "sub_repo"
    sub_script = _install_check(sub_repo, "archive_naming.py")
    sub_findings = sub_repo / "literature" / "findings"
    sub_findings.mkdir(parents=True)
    (sub_findings / "he2026flapsim.md").write_text(
        "# FlapSim\n\n- **Archive:** `flight/2026_He_FlapSim_MuJoCo.pdf`\n",
        encoding="utf-8",
    )
    sub_pdf = sub_repo / "literature" / "archive" / "flight" / "2026_He_FlapSim_MuJoCo.pdf"
    sub_pdf.parent.mkdir(parents=True)
    sub_pdf.write_bytes(b"%PDF-1.7\n")
    assert _run_check(sub_script).returncode == 0

    deep_pdf = sub_repo / "literature" / "archive" / "flight" / "sub" / "2026_He_TooDeep.pdf"
    deep_pdf.parent.mkdir(parents=True)
    deep_pdf.write_bytes(b"%PDF-1.7\n")
    assert _run_check(sub_script).returncode == 1


@pytest.mark.parametrize(
    "script_name",
    ("no_emoji_ascii.py", "ipynb_clean.py", "no_emoji.py", "no_local_paths.py", "floor_guard.py"),
)
def test_packs_git_prompt_disabled_and_timeout_returns_exit_2(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    script_name: str,
) -> None:
    script = _install_check(tmp_path, script_name)
    spec = importlib.util.spec_from_file_location(f"pack_timeout_{script.stem}", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    seen_envs: list[dict[str, str]] = []

    def raise_timeout(*_args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
        env = kwargs.get("env")
        if isinstance(env, dict):
            raw_env = cast(dict[object, object], env)
            seen_envs.append({str(k): str(v) for k, v in raw_env.items()})
        raise subprocess.TimeoutExpired(["git"], 15.0)

    monkeypatch.setattr(subprocess, "run", raise_timeout)
    assert module.main() == 2
    assert seen_envs
    assert seen_envs[0].get("GIT_TERMINAL_PROMPT") == "0"
    assert seen_envs[0].get("GIT_OPTIONAL_LOCKS") == "0"
