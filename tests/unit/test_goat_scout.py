"""Unit and integration tests for the zero-dependency headless skills/goat-scout tool."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import cast

from goatmap.core import __version__

REPO_ROOT = Path(__file__).resolve().parents[2]
SCOUT_DIR = REPO_ROOT / "skills" / "goat-scout"
SKILL_MD = SCOUT_DIR / "SKILL.md"
SCOUT_PY = SCOUT_DIR / "scripts" / "scout.py"

_ALLOWED_FRONTMATTER_KEYS = frozenset(
    {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
)
_FORBIDDEN_SUBSTRINGS = (
    "${CLAUDE_",
    "curl | sh",
    "irm | iex",
    "--no-verify",
    "--dangerously-",
)


def _load_strip_jsonc() -> Callable[[str], str]:
    spec = importlib.util.spec_from_file_location("goat_scout_module", SCOUT_PY)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    fn = module.strip_jsonc
    return cast(Callable[[str], str], fn)


def _parse_frontmatter(text: str) -> dict[str, object]:
    lines = text.splitlines()
    assert lines and lines[0] == "---"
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


def _git(repo: Path, *args: str) -> None:
    proc = subprocess.run(
        ["git", *args],
        cwd=repo,
        shell=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert proc.returncode == 0, f"git {' '.join(args)} failed: {proc.stderr}"


def _run_scout(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCOUT_PY), *args],
        cwd=REPO_ROOT,
        shell=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


def _make_sample_repo(repo: Path) -> None:
    repo.mkdir(parents=True, exist_ok=True)
    _git(repo, "init")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test User")

    (repo / "README.md").write_text("# Sample App\n", encoding="utf-8", newline="\n")
    (repo / "pyproject.toml").write_text(
        '[project]\nname = "sample-app"\n[tool.pytest.ini_options]\ntestpaths = ["tests"]\n',
        encoding="utf-8",
        newline="\n",
    )
    (repo / "tsconfig.json").write_text(
        '{\n  // path aliases\n  "compilerOptions": {\n'
        '    "baseUrl": ".",\n'
        '    "paths": { "@/*": ["web/*"], },\n'
        "  },\n}\n",
        encoding="utf-8",
        newline="\n",
    )
    (repo / "go.mod").write_text(
        "module example.com/demo\n\ngo 1.22\n", encoding="utf-8", newline="\n"
    )

    (repo / "src" / "pkg" / "alpha").mkdir(parents=True)
    (repo / "src" / "pkg" / "beta").mkdir(parents=True)
    (repo / "src" / "pkg" / "entry").mkdir(parents=True)
    (repo / "tests" / "unit").mkdir(parents=True)
    (repo / "web" / "ui").mkdir(parents=True)
    (repo / "web" / "shared").mkdir(parents=True)
    (repo / "cmd" / "api").mkdir(parents=True)
    (repo / "internal" / "store").mkdir(parents=True)
    (repo / "docs").mkdir(parents=True)

    (repo / "src" / "pkg" / "__init__.py").write_text("", encoding="utf-8", newline="\n")
    (repo / "src" / "pkg" / "alpha" / "mod_a.py").write_text(
        "from pkg.beta import mod_b\nVALUE_A = 1\n",
        encoding="utf-8",
        newline="\n",
    )
    (repo / "src" / "pkg" / "beta" / "mod_b.py").write_text(
        "from pkg.alpha import mod_a\nVALUE_B = mod_a.VALUE_A\n",
        encoding="utf-8",
        newline="\n",
    )
    (repo / "src" / "pkg" / "entry" / "cli.py").write_text(
        "from pkg.alpha import mod_a\n\ndef main() -> int:\n    return mod_a.VALUE_A\n",
        encoding="utf-8",
        newline="\n",
    )
    (repo / "tests" / "unit" / "test_mod_a.py").write_text(
        "from pkg.alpha import mod_a\n\ndef test_ok() -> None:\n    assert mod_a.VALUE_A == 1\n",
        encoding="utf-8",
        newline="\n",
    )
    (repo / "web" / "shared" / "util.ts").write_text(
        "export const hello = 'hi';\n",
        encoding="utf-8",
        newline="\n",
    )
    (repo / "web" / "ui" / "index.ts").write_text(
        "import { hello } from '@/shared/util';\nexport const msg = hello;\n",
        encoding="utf-8",
        newline="\n",
    )
    (repo / "internal" / "store" / "db.go").write_text(
        'package store\n\nfunc Ping() string { return "ok" }\n',
        encoding="utf-8",
        newline="\n",
    )
    (repo / "cmd" / "api" / "main.go").write_text(
        'package main\n\nimport "example.com/demo/internal/store"\n\n'
        "func main() { store.Ping() }\n",
        encoding="utf-8",
        newline="\n",
    )
    (repo / "docs" / "legacy.md").write_text(
        "# Legacy\n\nBroken [link](missing.md).\n\n```python\nprint(1)\n",
        encoding="utf-8",
        newline="\n",
    )

    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "chore: initial fixture")

    # Introduce one uncommitted change to exercise 1-hop diffRisk.
    (repo / "src" / "pkg" / "alpha" / "mod_a.py").write_text(
        "from pkg.beta import mod_b\nVALUE_A = 2\n",
        encoding="utf-8",
        newline="\n",
    )


def test_goat_scout_skill_and_headless_hygiene() -> None:
    assert not (SCOUT_DIR / "viewer.html").exists()
    assert not (SCOUT_DIR / "scout.py").exists()

    skill_raw = SKILL_MD.read_bytes()
    assert b"\r\n" not in skill_raw
    assert len(skill_raw) < 20480
    skill_text = skill_raw.decode("utf-8")
    assert skill_text.isascii()
    fm = _parse_frontmatter(skill_text)
    assert set(fm).issubset(_ALLOWED_FRONTMATTER_KEYS)
    assert fm["name"] == "goat-scout"
    assert fm.get("license") == "MIT"
    meta = cast(dict[str, str], fm["metadata"])
    assert meta.get("version") == __version__
    for token in _FORBIDDEN_SUBSTRINGS:
        assert token not in skill_text

    scout_raw = SCOUT_PY.read_bytes()
    assert b"\r\n" not in scout_raw
    scout_text = scout_raw.decode("utf-8")
    assert scout_text.isascii()
    assert "webbrowser" not in scout_text


def test_strip_jsonc_preserves_strings_and_strips_comments() -> None:
    strip_jsonc = _load_strip_jsonc()
    raw = (
        "{\n"
        '  // line comment\n'
        '  "url": "https://example.com/*keep*/", /* block comment */\n'
        '  "items": [1, 2, ],\n'
        "}\n"
    )
    parsed = cast(dict[str, object], json.loads(strip_jsonc(raw)))
    assert parsed["url"] == "https://example.com/*keep*/"
    assert parsed["items"] == [1, 2]


def test_scout_python_ts_go_cycles_blast_radius_and_preflight(tmp_path: Path) -> None:
    repo = tmp_path / "sample-repo"
    _make_sample_repo(repo)
    before_entries = sorted(p.relative_to(repo).as_posix() for p in repo.rglob("*"))

    out_json = tmp_path / "out" / "survey.json"
    proc = _run_scout(str(repo), "-o", str(out_json), "--stdout")
    assert proc.returncode == 0, proc.stderr
    assert "[PASS] scout" in proc.stdout
    assert out_json.is_file()
    brief_path = out_json.parent / "brief.md"
    assert brief_path.is_file()
    assert b"\r\n" not in out_json.read_bytes()
    brief_raw = brief_path.read_bytes()
    assert b"\r\n" not in brief_raw
    brief_text = brief_raw.decode("utf-8")
    assert brief_text.isascii()
    assert len(brief_text.splitlines()) <= 120
    assert "# Goat Scout Briefing:" in proc.stdout
    for expected in (
        "# Goat Scout Briefing:",
        "src/pkg/alpha",
        "broken-link",
        "heuristic",
        "baa init",
        "goat/config.toml",
    ):
        assert expected in brief_text, f"Missing '{expected}' in brief.md"

    # Scanning leaves the target repository completely untouched.
    after_entries = sorted(p.relative_to(repo).as_posix() for p in repo.rglob("*"))
    assert after_entries == before_entries

    survey = cast(dict[str, object], json.loads(out_json.read_text(encoding="utf-8")))
    assert survey["schemaVersion"] == 1
    assert survey["freshness"] == "dirty"
    assert isinstance(survey["gitCommitHash"], str) and len(survey["gitCommitHash"]) == 7

    nodes = cast(list[dict[str, object]], survey["nodes"])
    edges = cast(list[dict[str, object]], survey["edges"])
    node_map = {str(n["id"]): n for n in nodes}

    assert "mod:src/pkg/alpha" in node_map
    assert "mod:src/pkg/beta" in node_map
    assert "mod:web/ui" in node_map
    assert "mod:web/shared" in node_map
    assert "mod:cmd/api" in node_map
    assert "mod:internal/store" in node_map

    # Python import cycle alpha <-> beta detected.
    cycles = cast(list[list[str]], survey["cycles"])
    assert any("mod:src/pkg/alpha" in c and "mod:src/pkg/beta" in c for c in cycles)

    # TS alias (@/shared/util) and Go module import resolved.
    edge_tuples = {(str(e["source"]), str(e["target"]), str(e["type"])) for e in edges}
    assert ("mod:web/ui", "mod:web/shared", "imports") in edge_tuples
    assert ("mod:cmd/api", "mod:internal/store", "imports") in edge_tuples

    # Heuristic tested_by link emitted and marked heuristic.
    tested_edges = [
        e
        for e in edges
        if e.get("source") == "mod:src/pkg/alpha"
        and e.get("target") == "mod:tests/unit"
        and e.get("type") == "tested_by"
    ]
    assert tested_edges and tested_edges[0].get("heuristic") is True

    # Blast radius of alpha includes entry CLI.
    alpha_blast = cast(dict[str, object], node_map["mod:src/pkg/alpha"]["blastRadius"])
    direct = cast(list[str], alpha_blast["direct"])
    assert "mod:src/pkg/entry" in direct

    # Preflight catches broken link and unclosed fence in docs/legacy.md.
    preflight = cast(dict[str, object], survey["preflight"])
    issues = cast(list[dict[str, object]], preflight["mdIssues"])
    rules = {str(item["rule"]) for item in issues}
    assert "broken-link" in rules
    assert "unclosed-fence" in rules

    # 1-hop diffRisk captures dirty alpha module.
    diff_risk = cast(dict[str, object], survey["diffRisk"])
    assert "mod:src/pkg/alpha" in cast(list[str], diff_risk["changedNodes"])


def test_scout_impact_and_diff_pass_and_fail(tmp_path: Path) -> None:
    repo = tmp_path / "impact-repo"
    _make_sample_repo(repo)
    survey_path = tmp_path / "survey.json"
    assert _run_scout(str(repo), "-o", str(survey_path)).returncode == 0

    for target in (
        "mod:src/pkg/alpha",
        "src/pkg/alpha",
        r"src\pkg\alpha\mod_a.py",
    ):
        proc = _run_scout(str(repo), "--survey", str(survey_path), "--impact", target)
        assert proc.returncode == 0, f"{target} failed: {proc.stderr}"
        assert "[PASS] impact target=src/pkg/alpha" in proc.stdout
        assert "src/pkg/entry" in proc.stdout
        assert "heuristic" in proc.stdout
        assert "tests/unit" in proc.stdout

    # Prove It Fails: unknown target exits 1 with [FAIL] on stderr.
    bad_proc = _run_scout(str(repo), "--survey", str(survey_path), "--impact", "does/not/exist.py")
    assert bad_proc.returncode == 1
    assert "[FAIL]" in bad_proc.stderr

    # 1-hop working-tree diff report.
    diff_proc = _run_scout(str(repo), "--survey", str(survey_path), "--diff")
    assert diff_proc.returncode == 0, diff_proc.stderr
    assert "[PASS] diff" in diff_proc.stdout
    assert "freshness=dirty" in diff_proc.stdout
    assert "src/pkg/alpha" in diff_proc.stdout
    assert "tests/unit" in diff_proc.stdout


def test_scout_empty_and_large_clean_repos(tmp_path: Path) -> None:
    for size in (0, 32):
        repo = tmp_path / f"clean-{size}"
        repo.mkdir()
        for index in range(size):
            module = repo / "src" / "app" / f"long_module_name_{index:02d}"
            module.mkdir(parents=True, exist_ok=True)
            (module / "main.py").write_text("VALUE = 1\n", encoding="utf-8", newline="\n")
        before = sorted(repo.rglob("*"))
        proc = _run_scout(str(repo))
        assert proc.returncode == 0, proc.stderr
        survey_path = Path(proc.stdout.split("survey=", 1)[1].split(" brief=", 1)[0])
        brief_path = Path(proc.stdout.split("brief=", 1)[1].split(" nodes=", 1)[0])
        assert not survey_path.is_relative_to(repo)
        assert not brief_path.is_relative_to(repo)
        assert sorted(repo.rglob("*")) == before
        brief_raw = brief_path.read_bytes()
        assert b"\r\n" not in brief_raw
        brief_text = brief_raw.decode("utf-8")
        assert brief_text.isascii()
        assert len(brief_text.splitlines()) <= 120

        diff_proc = _run_scout(str(repo), "--survey", str(survey_path), "--diff")
        assert diff_proc.returncode == 0, diff_proc.stderr
        assert "dirty_files=0" in diff_proc.stdout


def test_scout_error_exit_code_2(tmp_path: Path) -> None:
    missing = tmp_path / "nope"
    proc_missing = _run_scout(str(missing))
    assert proc_missing.returncode == 2
    assert "[ERR]" in proc_missing.stderr

    repo = tmp_path / "err-repo"
    _make_sample_repo(repo)
    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{not valid json", encoding="utf-8", newline="\n")
    proc_bad = _run_scout(str(repo), "--survey", str(bad_json))
    assert proc_bad.returncode == 2
    assert "[ERR]" in proc_bad.stderr


def test_scout_large_module_impact_configs_slug_and_preflight(tmp_path: Path) -> None:
    repo = tmp_path / "big-repo"
    repo.mkdir()
    _git(repo, "init")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test User")

    # Add >6 non-code files alphabetically before tach.toml so node cap would drop it.
    for name in (
        ".github/workflows/a.yml",
        ".github/workflows/b.yml",
        ".github/workflows/c.yml",
        ".github/workflows/d.yml",
        "AGENTS.md",
        "Cargo.toml",
        "Dockerfile",
        "README.md",
        "pyproject.toml",
        "tach.toml",
    ):
        target = repo / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("# cfg\n", encoding="utf-8", newline="\n")

    # Module with 15 files; target file #15 must still resolve with --impact.
    pkg_dir = repo / "src" / "pkg" / "big"
    pkg_dir.mkdir(parents=True)
    for idx in range(15):
        (pkg_dir / f"m_{idx:02d}.py").write_text(f"VAL = {idx}\n", encoding="utf-8", newline="\n")

    # Preflight edge cases: %20 spaces, ../ escape to existing sibling file, local archive skip.
    outside = tmp_path / "outside.md"
    outside.write_text("# Outside\n", encoding="utf-8", newline="\n")
    (repo / "spaced file.md").write_text("# Spaced\n", encoding="utf-8", newline="\n")
    (repo / "docs").mkdir()
    (repo / "docs" / "check.md").write_text(
        "# Check\n"
        "[ok](../spaced%20file.md)\n"
        "[escape](../../outside.md)\n",
        encoding="utf-8",
        newline="\n",
    )
    local_arch = repo / "goat" / "literature" / "archive"
    local_arch.mkdir(parents=True)
    (local_arch / "bad.md").write_text("[broken](missing.md)\n", encoding="utf-8", newline="\n")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "chore: big fixture")

    # Run with "." as repo path so default output dir uses resolved repo name.
    proc = subprocess.run(
        [sys.executable, str(SCOUT_PY), "."],
        cwd=repo,
        shell=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    survey_path = Path(proc.stdout.split("survey=", 1)[1].split(" brief=", 1)[0])
    brief_path = Path(proc.stdout.split("brief=", 1)[1].split(" nodes=", 1)[0])
    assert survey_path.parent.name.startswith("big-repo-")
    assert "tach.toml" in brief_path.read_text(encoding="utf-8")

    survey = cast(dict[str, object], json.loads(survey_path.read_text(encoding="utf-8")))
    toolchain = cast(dict[str, object], survey["toolchain"])
    assert "tach.toml" in cast(list[str], toolchain["configFiles"])
    preflight = cast(dict[str, object], survey["preflight"])
    issues = cast(list[dict[str, object]], preflight["mdIssues"])
    assert any(
        i["path"] == "docs/check.md" and "../../outside.md" in str(i["message"]) for i in issues
    )
    assert not any("spaced%20file.md" in str(i["message"]) for i in issues)
    assert not any(str(i["path"]).startswith("goat/literature/archive/") for i in issues)

    impact_proc = _run_scout(
        str(repo), "--survey", str(survey_path), "--impact", "src/pkg/big/m_14.py"
    )
    assert impact_proc.returncode == 0, impact_proc.stderr
    assert "[PASS] impact target=src/pkg/big" in impact_proc.stdout
