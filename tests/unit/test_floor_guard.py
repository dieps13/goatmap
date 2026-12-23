"""Unit tests for vibe.gates.floor_guard."""

import json
import subprocess
from datetime import date
from pathlib import Path

import pytest

from vibe.core import (
    CommandsConfig,
    GatesConfig,
    PathsConfig,
    RepoConfig,
    VibeConfig,
)
from vibe.core.config import ExceptionEntry, RatchetRule
from vibe.gates.floor_guard import run_floor_guard


def _config(
    *,
    floor_patterns: tuple[str, ...] = (),
    ratchets: tuple[RatchetRule, ...] = (),
    exceptions: tuple[ExceptionEntry, ...] = (),
) -> VibeConfig:
    return VibeConfig(
        version=1,
        repo=RepoConfig(),
        paths=PathsConfig(),
        gates=GatesConfig(
            floor_patterns=floor_patterns,
            ratchets=ratchets,
            exceptions=exceptions,
        ),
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


def _init_repo_with_commit(repo_root: Path, files: dict[str, str] | None = None) -> None:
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


def test_floor_guard_passes_clean_diff_with_legacy_debt_tagged_markers_and_prose(
    tmp_path: Path,
) -> None:
    legacy_suppression = "#" + " no" + "qa"
    legacy_type = "#" + " type: ig" + "nore"
    tagged_one = "#" + " TO" + "DO(diep): follow up"
    tagged_two = "//" + " FIX" + "ME(#12): track issue"
    _init_repo_with_commit(
        tmp_path,
        {
            "app.py": f"old_val = 1  {legacy_suppression}\nother = 2  {legacy_type}\n",
            "docs/note.md": "initial\n",
            "vibe.toml": "version = 1\n",
        },
    )
    (tmp_path / "app.py").write_text(
        f"old_val = 1  {legacy_suppression}\n"
        f"other = 2  {legacy_type}\n"
        f"def add(a: int, b: int) -> int:\n"
        f"    {tagged_one}\n"
        f"    return a + b\n",
        encoding="utf-8",
    )
    (tmp_path / "web.js").write_text(f"{tagged_two}\nconst x = 1;\n", encoding="utf-8")
    (tmp_path / "docs/note.md").write_text(
        f"Docs mention {legacy_suppression} and {legacy_type} and " + "TO" + "DO: later\n",
        encoding="utf-8",
    )
    (tmp_path / "vibe.toml").write_text(
        f'version = 1\n[gates]\nfloor_patterns = ["{legacy_suppression}"]\n',
        encoding="utf-8",
    )

    result = run_floor_guard(tmp_path, _config())

    assert result.id == "floor-guard"
    assert result.status == "pass"
    assert result.findings == ()


@pytest.mark.parametrize(
    ("filename", "snippet", "expected_rule", "markers"),
    [
        ("a.py", "x = 1  " + "#" + " no" + "qa\n", "new-suppression", ("no" + "qa", "x = 1")),
        (
            "a.py",
            "x = 1  " + "#" + " type: ig" + "nore\n",
            "new-suppression",
            ("ig" + "nore", "x = 1"),
        ),
        (
            "a.py",
            "x = 1  " + "#" + " pragma: no cov" + "er\n",
            "new-suppression",
            ("cov" + "er", "x = 1"),
        ),
        (
            "a.py",
            "@pytest.mark." + "sk" + "ip\ndef f():\n    return 1\n",
            "new-suppression",
            ("pytest.mark", "sk" + "ip"),
        ),
        (
            "a.py",
            "@pytest.mark." + "xf" + "ail\ndef f():\n    return 1\n",
            "new-suppression",
            ("pytest.mark", "xf" + "ail"),
        ),
        (
            "a.js",
            "const k = 1; // no" + "semgrep\n",
            "new-suppression",
            ("no" + "semgrep", "const k"),
        ),
        (
            "a.yaml",
            "val: abc  " + "#" + " git" + "leaks:al" + "low\n",
            "new-suppression",
            ("git" + "leaks", "val: abc"),
        ),
        (
            "a.py",
            "def f():\n    raise " + "Not" + "Implemented" + "Error\n",
            "evasion-stub",
            ("Not" + "Implemented", "def f"),
        ),
        (
            "a.py",
            "try:\n    work()\nexcept Exception: " + "pa" + "ss\n",
            "evasion-stub",
            ("except Exception", "work()"),
        ),
        (
            "a.py",
            "try:\n    work()\nexcept:\n    " + "pa" + "ss\n",
            "evasion-stub",
            ("except:", "work()"),
        ),
        (
            "a.py",
            "#" + " TO" + "DO: later\n",
            "untagged-todo",
            ("TO" + "DO", "later"),
        ),
        (
            "a.js",
            "// " + "FIX" + "ME: soon\n",
            "untagged-todo",
            ("FIX" + "ME", "soon"),
        ),
        (
            "a.css",
            "/* " + "TO" + "DO clean up */\n",
            "untagged-todo",
            ("TO" + "DO", "clean up"),
        ),
    ],
)
def test_floor_guard_flags_added_violations_and_redacts_source(
    tmp_path: Path,
    filename: str,
    snippet: str,
    expected_rule: str,
    markers: tuple[str, ...],
) -> None:
    _init_repo_with_commit(tmp_path, {filename: "base = 0\n"})
    (tmp_path / filename).write_text(f"base = 0\n{snippet}", encoding="utf-8")

    result = run_floor_guard(tmp_path, _config())

    assert result.status == "fail"
    assert any(f.path == filename and f.rule == expected_rule for f in result.findings)
    _assert_redacted(result.to_dict(), markers)
    for finding in result.findings:
        for marker in markers:
            assert marker not in finding.message
            assert marker not in (finding.fix or "")


def test_floor_guard_flags_custom_floor_pattern_and_redacts(tmp_path: Path) -> None:
    banned = "FORBIDDEN_" + "TOKEN_XYZ"
    _init_repo_with_commit(tmp_path, {"mod.py": "ok = 1\n"})
    (tmp_path / "mod.py").write_text(f"ok = 1\nval = '{banned}'\n", encoding="utf-8")

    result = run_floor_guard(tmp_path, _config(floor_patterns=(r"FORBIDDEN_TOKEN_\w+",)))

    assert result.status == "fail"
    assert len(result.findings) == 1
    assert result.findings[0].path == "mod.py"
    assert result.findings[0].line == 2
    assert result.findings[0].rule == "new-suppression"
    _assert_redacted(result.to_dict(), (banned, "val ="))


def test_floor_guard_scans_untracked_python_and_skips_binary(tmp_path: Path) -> None:
    cheat = "#" + " no" + "qa"
    _init_repo_with_commit(tmp_path)
    (tmp_path / "new_mod.py").write_text(f"x = 1\ny = 2  {cheat}\n", encoding="utf-8")
    (tmp_path / "blob.py").write_bytes(b"hdr\x00" + cheat.encode("ascii"))

    result = run_floor_guard(tmp_path, _config())

    assert result.status == "fail"
    assert len(result.findings) == 1
    assert result.findings[0].path == "new_mod.py"
    assert result.findings[0].line == 2
    assert result.findings[0].rule == "new-suppression"
    _assert_redacted(result.to_dict(), ("no" + "qa", "y = 2"))


def test_floor_guard_flags_deleted_test_and_reduced_assertions(tmp_path: Path) -> None:
    _init_repo_with_commit(
        tmp_path,
        {
            "tests/test_sample.py": (
                "def test_one():\n"
                "    assert 1 == 1\n"
                "    assert 2 == 2\n"
                "\n"
                "def test_two():\n"
                "    assert 3 == 3\n"
            ),
        },
    )
    (tmp_path / "tests/test_sample.py").write_text(
        "def test_one():\n    assert 1 == 1\n",
        encoding="utf-8",
    )

    result = run_floor_guard(tmp_path, _config())

    assert result.status == "fail"
    rules = {f.rule for f in result.findings if f.path == "tests/test_sample.py"}
    assert rules == {"deleted-test", "reduced-assertions"}
    _assert_redacted(result.to_dict(), ("def test_two", "assert 3 == 3", "assert 2 == 2"))


def test_floor_guard_returns_error_on_invalid_base_ref(tmp_path: Path) -> None:
    _init_repo_with_commit(tmp_path)

    result = run_floor_guard(tmp_path, _config(), base="nonexistent-ref")

    assert result.status == "error"
    assert len(result.findings) == 1
    assert result.findings[0].rule == "floor-guard-error"


def test_floor_guard_returns_error_on_invalid_custom_regex(tmp_path: Path) -> None:
    _init_repo_with_commit(tmp_path)

    result = run_floor_guard(tmp_path, _config(floor_patterns=("[unclosed",)))

    assert result.status == "error"
    assert len(result.findings) == 1
    assert result.findings[0].rule == "floor-guard-error"


def test_floor_guard_returns_error_on_non_git_directory(tmp_path: Path) -> None:
    result = run_floor_guard(tmp_path, _config())

    assert result.status == "error"
    assert len(result.findings) == 1
    assert result.findings[0].rule == "floor-guard-error"


def test_floor_guard_decodes_git_quoted_paths_and_skips_url_slashes(tmp_path: Path) -> None:
    rel = "caf\u00e9.py"
    cheat = "#" + " no" + "qa"
    _init_repo_with_commit(tmp_path, {rel: "url = 'https://example.com'\n"})
    (tmp_path / rel).write_text(
        "url = 'https://example.com/" + "TO" + "DO'\n" + f"val = 1  {cheat}\n",
        encoding="utf-8",
    )

    result = run_floor_guard(tmp_path, _config())

    assert result.status == "fail"
    assert len(result.findings) == 1
    assert result.findings[0].path == rel
    assert result.findings[0].line == 2
    assert result.findings[0].rule == "new-suppression"
    _assert_redacted(result.to_dict(), ("no" + "qa", "val = 1", "example.com"))


def test_floor_guard_returns_error_for_symlinked_untracked_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _init_repo_with_commit(tmp_path)
    (tmp_path / "linked.py").write_text("x = 1\n", encoding="utf-8")
    original_is_symlink = Path.is_symlink

    def fake_is_symlink(self: Path) -> bool:
        if self.name == "linked.py":
            return True
        return original_is_symlink(self)

    monkeypatch.setattr(Path, "is_symlink", fake_is_symlink)

    result = run_floor_guard(tmp_path, _config())

    assert result.status == "error"
    assert len(result.findings) == 1
    assert result.findings[0].rule == "floor-guard-error"


def test_floor_guard_catches_deleted_test_file(tmp_path: Path) -> None:
    _init_repo_with_commit(
        tmp_path,
        {"tests/test_gone.py": "def test_removed():\n    assert 1 == 1\n"},
    )
    (tmp_path / "tests" / "test_gone.py").unlink()

    result = run_floor_guard(tmp_path, _config())

    assert result.status == "fail"
    rules = {(f.path, f.rule) for f in result.findings}
    assert ("tests/test_gone.py", "deleted-test") in rules
    assert ("tests/test_gone.py", "reduced-assertions") in rules


def test_floor_guard_handles_mnemonic_prefix_and_bare_cr(tmp_path: Path) -> None:
    cheat = "#" + " no" + "qa"
    _init_repo_with_commit(
        tmp_path,
        {
            "tests/test_helper.py": "def test_a():\n    assert 1 == 1\n",
            "app.py": "x = 0\n",
        },
    )
    subprocess.run(
        ["git", "config", "diff.mnemonicPrefix", "true"],
        cwd=tmp_path,
        shell=False,
        check=True,
        capture_output=True,
    )
    (tmp_path / "tests" / "test_helper.py").write_text(
        "def test_a():\n    pass\n",
        encoding="utf-8",
    )
    (tmp_path / "app.py").write_bytes(f"x = 1\r{cheat}\n".encode())

    result = run_floor_guard(tmp_path, _config())

    assert result.status == "fail"
    rules = {(f.path, f.rule) for f in result.findings}
    assert ("tests/test_helper.py", "reduced-assertions") in rules
    assert ("app.py", "new-suppression") in rules


@pytest.mark.parametrize(
    ("filename", "snippet", "expected_rule", "markers"),
    [
        (
            "web.ts",
            "const a = 1; // es" + "lint-dis" + "able\n",
            "new-suppression",
            ("es" + "lint", "const a"),
        ),
        (
            "web.ts",
            "// @" + "ts-ig" + "nore\nconst b = 2;\n",
            "new-suppression",
            ("ts-ig" + "nore", "const b"),
        ),
        (
            "web.test.ts",
            "it." + "sk" + "ip('later', () => { expect(1).toBe(1); });\n",
            "new-suppression",
            ("later",),
        ),
        (
            "web.ts",
            "try { work(); } ca" + "tch (err) {}\n",
            "evasion-stub",
            ("work()",),
        ),
        (
            "svc.go",
            "// no" + "lint\nfunc f() {}\n",
            "new-suppression",
            ("no" + "lint",),
        ),
        (
            "svc.go",
            'func f() { pa' + 'nic("not ' + 'implemented") }\n',
            "evasion-stub",
            ("not " + "implemented",),
        ),
        (
            "lib.rs",
            "#![al" + "low(dead_code)]\nfn f() {}\n",
            "new-suppression",
            ("dead_code",),
        ),
        (
            "lib.rs",
            "fn f() { un" + "implemented!(); }\n",
            "evasion-stub",
            ("un" + "implemented",),
        ),
    ],
)
def test_floor_guard_flags_js_go_rust_violations_and_redacts(
    tmp_path: Path,
    filename: str,
    snippet: str,
    expected_rule: str,
    markers: tuple[str, ...],
) -> None:
    _init_repo_with_commit(tmp_path, {filename: "base\n"})
    (tmp_path / filename).write_text(f"base\n{snippet}", encoding="utf-8")

    result = run_floor_guard(tmp_path, _config())

    assert result.status == "fail"
    assert any(f.path == filename and f.rule == expected_rule for f in result.findings)
    _assert_redacted(result.to_dict(), markers)


def test_floor_guard_checks_js_go_rust_test_floor_and_clean_pass(tmp_path: Path) -> None:
    _init_repo_with_commit(
        tmp_path,
        {
            "app.test.ts": "test('adds', () => {\n  expect(1 + 1).toBe(2);\n});\n",
            "app_test.go": "func TestAdd(t *testing.T) {\n\tt.Fatal(\"bad\")\n}\n",
            "tests/app_test.rs": "#[test]\nfn adds() {\n    assert_eq!(1 + 1, 2);\n}\n",
            "clean.ts": "export const ok = (x: number): number => x + 1;\n",
            "clean.go": "package app\nfunc Ok(x int) int { return x + 1 }\n",
            "clean.rs": "pub fn ok(x: i32) -> i32 { x + 1 }\n",
        },
    )
    clean_result = run_floor_guard(tmp_path, _config())
    assert clean_result.status == "pass"

    (tmp_path / "app.test.ts").write_text("// emptied\n", encoding="utf-8")
    (tmp_path / "app_test.go").write_text("package app\n", encoding="utf-8")
    (tmp_path / "tests" / "app_test.rs").write_text("// emptied\n", encoding="utf-8")

    result = run_floor_guard(tmp_path, _config())

    assert result.status == "fail"
    rules = {(f.path, f.rule) for f in result.findings}
    assert ("app.test.ts", "deleted-test") in rules
    assert ("app.test.ts", "reduced-assertions") in rules
    assert ("app_test.go", "deleted-test") in rules
    assert ("app_test.go", "reduced-assertions") in rules
    assert ("tests/app_test.rs", "deleted-test") in rules
    assert ("tests/app_test.rs", "reduced-assertions") in rules


def test_floor_guard_avoids_js_prod_false_positives_and_catches_inline_rust_tests(
    tmp_path: Path,
) -> None:
    _init_repo_with_commit(
        tmp_path,
        {
            "src/query.ts": "export const run = (q: any) => q;\n",
            "src/lib.rs": (
                "#[cfg(test)]\n"
                "mod tests {\n"
                "    #[test]\n"
                "    fn works() {\n"
                "        assert_eq!(2, 2);\n"
                "    }\n"
                "}\n"
            ),
        },
    )
    (tmp_path / "src" / "query.ts").write_text(
        "export const run = (q: any) => q.skip(10);\n"
        "export const list = (a: any) => a.todo();\n",
        encoding="utf-8",
    )
    (tmp_path / "src" / "lib.rs").write_text("// removed inline test\n", encoding="utf-8")

    result = run_floor_guard(tmp_path, _config())

    assert result.status == "fail"
    rules = {(f.path, f.rule) for f in result.findings}
    assert all(path != "src/query.ts" for path, _ in rules)
    assert ("src/lib.rs", "deleted-test") in rules
    assert ("src/lib.rs", "reduced-assertions") in rules


def test_floor_guard_evaluates_ratchets_and_preserves_distinct_findings(tmp_path: Path) -> None:
    _init_repo_with_commit(
        tmp_path,
        {"cfg.toml": "min_cov = 80\nmax_warn = 5\n"},
    )
    (tmp_path / "cfg.toml").write_text(
        "min_cov = 70\nmax_warn = 8\n",
        encoding="utf-8",
    )
    cfg = _config(
        ratchets=(
            RatchetRule("cov", "cfg.toml", r"min_cov\s*=\s*([0-9]+)", "min", "external"),
            RatchetRule("warn", "cfg.toml", r"max_warn\s*=\s*([0-9]+)", "max", "project"),
        ),
        exceptions=(
            ExceptionEntry("old-1", "t", "r", "2026-01-01"),
            ExceptionEntry("old-2", "t", "r", "2026-01-02"),
        ),
    )

    result = run_floor_guard(tmp_path, cfg, today=date(2026, 6, 1))
    assert result.status == "fail"
    ratchet_msgs = [f.message for f in result.findings if f.rule == "ratchet-loosened"]
    expired_msgs = [f.message for f in result.findings if f.rule == "exception-expired"]
    assert len(ratchet_msgs) == 2
    assert len(expired_msgs) == 2
    assert any("cov" in msg for msg in ratchet_msgs)
    assert any("warn" in msg for msg in ratchet_msgs)
    assert any("old-1" in msg for msg in expired_msgs)
    assert any("old-2" in msg for msg in expired_msgs)


def test_floor_guard_active_vs_expired_floor_waiver(tmp_path: Path) -> None:
    cheat = "#" + " no" + "qa"
    _init_repo_with_commit(tmp_path, {"app.py": "x = 1\n"})
    (tmp_path / "app.py").write_text(f"x = 1\ny = 2  {cheat}\n", encoding="utf-8")

    active_cfg = _config(
        exceptions=(
            ExceptionEntry("floor:new-suppression:app.py", "team", "legacy", "2026-06-01"),
        )
    )
    active_result = run_floor_guard(tmp_path, active_cfg, today=date(2026, 6, 1))
    assert active_result.status == "pass"
    assert active_result.findings == ()

    expired_cfg = _config(
        exceptions=(
            ExceptionEntry("floor:new-suppression:app.py", "team", "legacy", "2026-05-31"),
        )
    )
    expired_result = run_floor_guard(tmp_path, expired_cfg, today=date(2026, 6, 1))
    assert expired_result.status == "fail"
    rules = {(f.path, f.rule) for f in expired_result.findings}
    assert ("app.py", "new-suppression") in rules
    assert ("vibe.toml", "exception-expired") in rules


def test_floor_guard_returns_error_for_non_numeric_ratchet_match(tmp_path: Path) -> None:
    _init_repo_with_commit(tmp_path, {"cfg.toml": "min_cov = invalid\n"})
    cfg = _config(
        ratchets=(RatchetRule("cov", "cfg.toml", r"min_cov\s*=\s*(\S+)", "min"),),
    )

    result = run_floor_guard(tmp_path, cfg, today=date(2026, 6, 1))
    assert result.status == "error"
    assert len(result.findings) == 1
    assert result.findings[0].rule == "floor-guard-error"
