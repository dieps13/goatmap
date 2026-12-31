"""Unit tests for the single-source show-me-the-goat skill pack and plugin manifests."""

import json
import os
import re
import shutil
import subprocess
import sys
import venv
from pathlib import Path
from typing import cast

from baa.core import __version__

REPO_ROOT = Path(__file__).resolve().parents[2]
SKILL_DIR = REPO_ROOT / "skills" / "goat-trail"
SKILL_MD = SKILL_DIR / "SKILL.md"
REFS_DIR = SKILL_DIR / "references"
PACKS_CRAFT = REPO_ROOT / "packs" / "craft"
PACKS_CHECKS = REPO_ROOT / "packs" / "checks"

_ALLOWED_FRONTMATTER_KEYS = frozenset(
    {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
)
_MANIFEST_PATHS = (
    ".claude-plugin/plugin.json",
    ".claude-plugin/marketplace.json",
    ".codex-plugin/plugin.json",
    ".cursor-plugin/plugin.json",
    "opencode.json",
    "gemini-extension.json",
)
_FORBIDDEN_SUBSTRINGS = (
    "${CLAUDE_",
    "curl | sh",
    "irm | iex",
    "--no-verify",
    "--dangerously-",
)
_MD_LINK_RE = re.compile(r"(?<!!)\[[^\]]*\]\(([^)]+)\)")
_TABLE_BACKTICK_RE = re.compile(r"^\|\s*`([^`]+\.(?:md|py))`\s*\|", re.MULTILINE)


def _parse_frontmatter(text: str) -> dict[str, object]:
    lines = text.splitlines()
    assert lines and lines[0] == "---", "Missing opening frontmatter fence"
    end_idx = lines.index("---", 1)
    data: dict[str, object] = {}
    current_nested: dict[str, str] | None = None
    for line in lines[1:end_idx]:
        if not line.strip():
            continue
        if line.startswith("  ") and current_nested is not None:
            k, _, v = line.strip().partition(":")
            current_nested[k.strip()] = v.strip().strip('"')
            continue
        k, _, v = line.partition(":")
        key = k.strip()
        val = v.strip()
        if not val:
            nested: dict[str, str] = {}
            data[key] = nested
            current_nested = nested
        else:
            data[key] = val.strip('"')
            current_nested = None
    return data


def test_skill_frontmatter_size_links_and_safety() -> None:
    raw = SKILL_MD.read_bytes()
    assert b"\r\n" not in raw, "SKILL.md must use LF line endings"
    assert len(raw) < 20480, "SKILL.md must stay under 20 KB compaction cap"
    text = raw.decode("utf-8")
    assert text.isascii(), "SKILL.md must be pure ASCII"

    fm = _parse_frontmatter(text)
    assert set(fm).issubset(_ALLOWED_FRONTMATTER_KEYS)
    assert (REPO_ROOT / "LICENSE").is_file(), "Missing root LICENSE file"
    assert fm["name"] == "goat-trail"
    assert fm.get("license") == "MIT"
    desc = fm["description"]
    assert isinstance(desc, str) and 1 <= len(desc) <= 1024
    raw_metadata = fm["metadata"]
    assert isinstance(raw_metadata, dict)
    metadata = cast(dict[str, str], raw_metadata)
    assert metadata.get("version") == __version__

    # Every link in SKILL.md stays one-hop inside references/.
    links = _MD_LINK_RE.findall(text)
    assert links, "Expected references/ links in SKILL.md"
    assert "references/setup-interview.md" in links
    for target in links:
        assert ".." not in target
        assert target.startswith("references/")
        assert (SKILL_DIR / target).is_file(), f"Missing link target: {target}"

    for md_path in sorted(SKILL_DIR.rglob("*.md")):
        md_raw = md_path.read_bytes()
        assert b"\r\n" not in md_raw, f"CRLF found in {md_path}"
        md_text = md_raw.decode("utf-8")
        assert md_text.isascii(), f"Non-ASCII found in {md_path}"
        for token in _FORBIDDEN_SUBSTRINGS:
            assert token not in md_text, f"Forbidden token '{token}' in {md_path}"

    for ref_path in sorted(REFS_DIR.glob("*.md")):
        ref_text = ref_path.read_text(encoding="utf-8")
        assert "](" not in ref_text, f"Outbound link found in {ref_path}"


def test_plugin_manifests_valid_and_synced() -> None:
    for rel in _MANIFEST_PATHS:
        path = REPO_ROOT / rel
        raw = path.read_bytes()
        assert b"\r\n" not in raw, f"CRLF found in {rel}"
        text = raw.decode("utf-8")
        assert text.isascii(), f"Non-ASCII found in {rel}"
        raw_payload: object = json.loads(text)
        assert isinstance(raw_payload, dict), f"{rel} must contain a JSON object"
        payload = cast(dict[str, object], raw_payload)
        if rel != "opencode.json":
            assert payload.get("name") == "show-me-the-goat"
            assert "dieps13/goatmap" not in text, f"Stale repo URL in {rel}"
        if "version" in payload:
            assert payload["version"] == __version__, f"Version drift in {rel}"
        if rel in (
            ".claude-plugin/plugin.json",
            ".codex-plugin/plugin.json",
            ".cursor-plugin/plugin.json",
        ):
            assert payload.get("license") == "MIT", f"Missing MIT license in {rel}"
        if "skills" in payload:
            raw_skills = payload["skills"]
            if isinstance(raw_skills, str):
                entries: list[object] = [raw_skills]
            elif isinstance(raw_skills, list):
                entries = cast(list[object], raw_skills)
            else:
                raise AssertionError(f"Invalid skills field in {rel}")
            assert entries
            for entry in entries:
                assert isinstance(entry, str)
                target = (REPO_ROOT / entry).resolve()
                assert target == (REPO_ROOT / "skills").resolve()
                assert target.is_dir()

    gemini_raw: object = json.loads((REPO_ROOT / "gemini-extension.json").read_text("utf-8"))
    assert isinstance(gemini_raw, dict)
    assert "contextFileName" not in cast(dict[str, object], gemini_raw)


def test_skill_packs_menu_matches_packs_dirs() -> None:
    menu_text = (REFS_DIR / "packs-menu.md").read_text(encoding="utf-8")
    listed = set(_TABLE_BACKTICK_RE.findall(menu_text))
    actual_craft = {p.name for p in PACKS_CRAFT.glob("*.md")}
    actual_checks = {p.name for p in PACKS_CHECKS.glob("*.py")}
    assert actual_craft | actual_checks == listed


def test_readme_and_packs_prompt_first_onboarding() -> None:
    readme_raw = (REPO_ROOT / "README.md").read_bytes()
    packs_raw = (REPO_ROOT / "packs" / "README.md").read_bytes()
    assert b"\r\n" not in readme_raw
    assert b"\r\n" not in packs_raw
    readme = readme_raw.decode("utf-8")
    packs_readme = packs_raw.decode("utf-8")
    assert readme.isascii()
    assert packs_readme.isascii()

    for expected in (
        "skills/goat-trail/SKILL.md",
        "skills/goat-trail/references/setup-interview.md",
        "skills/goat-scout/SKILL.md",
        "packs/README.md",
        "dieps13/show-me-the-goat",
        "baa init",
        "baa check",
        "Gate 1",
        "without overwriting existing",
    ):
        assert expected in readme, f"Missing '{expected}' in README.md"
    assert "dieps13/goatmap" not in readme
    assert "dieps13/show-me-the-goat" in packs_readme
    assert "dieps13/goatmap" not in packs_readme

    readme_public = readme.split("<details>", 1)[0]
    commands_ref = (REFS_DIR / "commands.md").read_text(encoding="utf-8")
    for forbidden in ("uvx", "pip install", "--profile", "--hooks"):
        assert forbidden not in readme_public, f"Stale '{forbidden}' found in README.md"
        assert forbidden not in commands_ref, f"Stale '{forbidden}' found in commands.md"
    for forbidden_full in (
        "uvx",
        "pip install git+",
        "pip install goatmap",
        "--profile",
        "--hooks",
    ):
        assert forbidden_full not in readme, f"Stale '{forbidden_full}' found in README.md"

    for expected in (
        "packs/README.md",
        "Gate 1",
        "without overwriting existing",
        "baa check",
    ):
        assert expected in packs_readme, f"Missing '{expected}' in packs/README.md"


def test_plugin_baa_runner_in_empty_venv_without_pip(tmp_path: Path) -> None:
    runner = SKILL_DIR / "scripts" / "baa.py"
    raw_runner = runner.read_bytes()
    assert b"\r\n" not in raw_runner
    assert raw_runner.decode("utf-8").isascii()

    venv_dir = tmp_path / "empty-venv"
    venv.EnvBuilder(with_pip=False).create(venv_dir)
    venv_python = (
        venv_dir / "Scripts" / "python.exe"
        if os.name == "nt"
        else venv_dir / "bin" / "python"
    )
    clean_env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    clean_env["PYTHONNOUSERSITE"] = "1"

    def run_py(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [str(venv_python), *args],
            cwd=tmp_path,
            env=clean_env,
            shell=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )

    # Confirm the isolated venv has no installed baa package.
    assert run_py("-c", "import baa").returncode != 0

    ver = run_py(str(runner), "--version")
    assert ver.returncode == 0, ver.stderr
    assert ver.stdout.strip() == f"baa {__version__}"

    # Simulate an editable .pth or PYTHONPATH listing src/ after scripts/.
    shadow_env = dict(clean_env)
    shadow_env["PYTHONPATH"] = str(REPO_ROOT / "src")
    shadow_ver = subprocess.run(
        [str(venv_python), str(runner), "--version"],
        cwd=tmp_path,
        env=shadow_env,
        shell=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert shadow_ver.returncode == 0, shadow_ver.stderr
    assert shadow_ver.stdout.strip() == f"baa {__version__}"

    repo = tmp_path / "pluginrepo"
    repo.mkdir()
    for git_args in (
        ("init",),
        ("config", "user.email", "test@example.com"),
        ("config", "user.name", "Test User"),
    ):
        proc = subprocess.run(
            ["git", *git_args],
            cwd=repo,
            shell=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        assert proc.returncode == 0, proc.stderr

    init_proc = run_py(
        str(runner), "-C", str(repo), "init", "--with", "specs,briefs,literature"
    )
    assert init_proc.returncode == 0, init_proc.stderr
    assert not (repo / ".githooks" / "pre-commit").exists()

    st_proc = run_py(str(runner), "-C", str(repo), "status", "--json")
    assert st_proc.returncode == 0, st_proc.stderr
    st_payload = json.loads(st_proc.stdout)
    hooks_item = next(item for item in st_payload["health"] if item["id"] == "hooks")
    assert hooks_item["status"] == "pass"

    chk_proc = run_py(str(runner), "-C", str(repo), "check", "--json")
    assert chk_proc.returncode == 0, chk_proc.stderr
    chk_payload = json.loads(chk_proc.stdout)
    assert len(chk_payload["checks"]) == 7
    assert all(item["status"] == "pass" for item in chk_payload["checks"])

    assert run_py(str(runner), "-C", str(repo), "init", "--hooks").returncode == 2
    assert run_py(str(runner), "-C", str(repo), "init", "--profile", "lab").returncode == 2
    bad_proc = run_py(str(runner), "doctor")
    assert bad_proc.returncode == 2

    # Copying only scripts/baa.py without src/ exits 2 cleanly with a fix hint.
    standalone_runner = tmp_path / "standalone" / "scripts" / "baa.py"
    standalone_runner.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(runner, standalone_runner)
    missing_proc = run_py(str(standalone_runner), "--version")
    assert missing_proc.returncode == 2
    assert "[ERR]" in missing_proc.stderr
    assert "fix:" in missing_proc.stderr


def test_action_yml_and_no_pypi_or_packaging(tmp_path: Path) -> None:
    import textwrap

    assert not (REPO_ROOT / ".github" / "workflows" / "publish.yml").exists()

    pyproject_text = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert "[build-system]" not in pyproject_text
    assert "[project.scripts]" not in pyproject_text

    action_path = REPO_ROOT / "action.yml"
    raw = action_path.read_bytes()
    assert b"\r\n" not in raw
    text = raw.decode("utf-8")
    assert text.isascii()
    assert "skills/goat-trail/scripts/baa.py" in text
    assert "pip install" not in text
    assert "  base:" in text
    assert "GOAT_BASE: ${{ inputs.base }}" in text
    assert "GOAT_MERGE_GROUP_BASE_REF: ${{ github.event.merge_group.base_ref }}" in text
    assert "merge_group" in text
    assert "run: |" in text
    run_block = text.split("run: |", 1)[1]
    assert "${{ inputs." not in run_block

    py_block = run_block.split("python - <<'EOF'\n", 1)[1].rsplit("\n        EOF", 1)[0]
    py_script = textwrap.dedent(py_block)

    fake_action = tmp_path / "fake_action"
    fake_runner = fake_action / "skills" / "goat-trail" / "scripts" / "baa.py"
    fake_runner.parent.mkdir(parents=True)
    fake_runner.write_text(
        "import sys; print('ARGS=' + ' '.join(sys.argv[1:]))\n",
        encoding="utf-8",
    )

    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init"], cwd=repo, shell=False, check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"],
        cwd=repo,
        shell=False,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "Test User"],
        cwd=repo,
        shell=False,
        check=True,
        capture_output=True,
    )
    (repo / "README.md").write_text("# Demo\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, shell=False, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "init"],
        cwd=repo,
        shell=False,
        check=True,
        capture_output=True,
    )

    def run_action(extra_env: dict[str, str]) -> subprocess.CompletedProcess[str]:
        env = {
            **os.environ,
            "GOAT_ACTION_PATH": str(fake_action),
            "GOAT_CMD": "check",
            "GOAT_DIR": str(repo),
            "GOAT_ARGS": "",
            "GOAT_BASE": "",
            "GITHUB_EVENT_NAME": "",
            "GITHUB_BASE_REF": "",
            "GOAT_MERGE_GROUP_BASE_REF": "",
            **extra_env,
        }
        return subprocess.run(
            [sys.executable, "-c", py_script],
            env=env,
            shell=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )

    # Missing origin/main fails closed with exit 2 and fetch-depth guidance.
    shallow_pr = run_action({"GITHUB_EVENT_NAME": "pull_request", "GITHUB_BASE_REF": "main"})
    assert shallow_pr.returncode == 2
    assert "fetch-depth: 0" in shallow_pr.stderr

    # With origin/main present, both pull_request and merge_group pass --base origin/main.
    head_sha = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=repo,
        shell=False,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    subprocess.run(
        ["git", "update-ref", "refs/remotes/origin/main", head_sha],
        cwd=repo,
        shell=False,
        check=True,
        capture_output=True,
    )
    ok_pr = run_action({"GITHUB_EVENT_NAME": "pull_request", "GITHUB_BASE_REF": "main"})
    assert ok_pr.returncode == 0
    assert "--base origin/main" in ok_pr.stdout

    ok_mg = run_action(
        {"GITHUB_EVENT_NAME": "merge_group", "GOAT_MERGE_GROUP_BASE_REF": "refs/heads/main"}
    )
    assert ok_mg.returncode == 0
    assert "--base origin/main" in ok_mg.stdout
