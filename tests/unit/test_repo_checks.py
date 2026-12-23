"""Unit tests for self-hosted repository checks under .vibe/checks/."""

import importlib.util
import subprocess
from pathlib import Path
from typing import Protocol, cast

REPO_ROOT = Path(__file__).resolve().parents[2]
CHECK_SCRIPT = REPO_ROOT / ".vibe" / "checks" / "03_cli_docs_and_hooks.py"


class _CliDocsCheckModule(Protocol):
    def check_docs_cli_drift(self, root: Path) -> list[str]: ...
    def check_pre_commit_exec_mode(self, root: Path) -> list[str]: ...


def _load_check_module() -> _CliDocsCheckModule:
    spec = importlib.util.spec_from_file_location("vibe_cli_docs_check", CHECK_SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return cast(_CliDocsCheckModule, module)


def test_cli_docs_drift_passes_on_repo_and_flags_bad_docs(tmp_path: Path) -> None:
    mod = _load_check_module()

    assert mod.check_docs_cli_drift(REPO_ROOT) == []
    assert mod.check_pre_commit_exec_mode(REPO_ROOT) == []

    (tmp_path / "README.md").write_text(
        "# Demo\n\n"
        "Run `vibe bogus` and `vibe check --nonexistent-flag`.\n\n"
        "```powershell\n"
        "vibe -C repo check --stage full\n"
        "vibe init --install-hooks\n"
        ".venv\\Scripts\\vibe.exe check --bad-path-flag\n"
        "command -v vibe && vibe chained-bogus\n"
        "vibe doctor --bad-flag\n"
        'vibe memory add --scope project --body "note"\n'
        'vibe -C repo memory add --scope project --body "note"\n'
        'vibe memory add --scope project --body "-note"\n'
        'vibe memory recall "note" --max-tokens 500 --no-fence\n'
        "vibe memory bogus\n"
        "vibe memory add --bad-mem-flag\n"
        "vibe memory --scope project add\n"
        "vibe memory doctor --scope team\n"
        "```\n",
        encoding="utf-8",
    )
    errors = mod.check_docs_cli_drift(tmp_path)
    assert len(errors) == 9
    assert any("unknown vibe subcommand 'bogus'" in err for err in errors)
    assert any("unknown flag '--nonexistent-flag' for vibe check" in err for err in errors)
    assert any("unknown flag '--bad-path-flag' for vibe check" in err for err in errors)
    assert any("unknown vibe subcommand 'chained-bogus'" in err for err in errors)
    assert any("unknown flag '--bad-flag' for vibe doctor" in err for err in errors)
    assert any("unknown vibe memory subcommand 'bogus'" in err for err in errors)
    assert any("unknown flag '--bad-mem-flag' for vibe memory add" in err for err in errors)
    assert any("unknown flag '--scope' for vibe memory" in err for err in errors)
    assert any("unknown flag '--scope' for vibe memory doctor" in err for err in errors)


def test_pre_commit_exec_mode_flags_non_exec_and_non_git(tmp_path: Path) -> None:
    mod = _load_check_module()

    non_git = tmp_path / "non_git"
    non_git.mkdir()
    assert mod.check_pre_commit_exec_mode(non_git) != []

    repo = tmp_path / "repo"
    hook = repo / ".githooks" / "pre-commit"
    hook.parent.mkdir(parents=True)
    hook.write_text("#!/usr/bin/env sh\nexit 0\n", encoding="utf-8")
    subprocess.run(["git", "init"], cwd=repo, shell=False, check=True, capture_output=True)
    subprocess.run(
        ["git", "add", ".githooks/pre-commit"],
        cwd=repo,
        shell=False,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "update-index", "--chmod=-x", ".githooks/pre-commit"],
        cwd=repo,
        shell=False,
        check=True,
        capture_output=True,
    )
    errors = mod.check_pre_commit_exec_mode(repo)
    assert len(errors) == 1
    assert "100644" in errors[0]
