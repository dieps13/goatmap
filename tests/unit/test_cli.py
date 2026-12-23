"""Unit and CLI contract tests for `vibe` entry point and `vibe doctor`."""

import io
import json
import subprocess
import sys
from pathlib import Path

import pytest

from vibe.cli import main
from vibe.cli.formatters import configure_stdio
from vibe.core import CONFIG_FILENAME, MANIFEST_FILENAME, STATE_DIR, __version__, sha256_file


def _git_init(repo_dir: Path) -> None:
    subprocess.run(["git", "init"], cwd=repo_dir, shell=False, check=True, capture_output=True)


def _create_valid_repo(repo_dir: Path, *, executable: str | None = None) -> Path:
    _git_init(repo_dir)
    agents = repo_dir / "AGENTS.md"
    agents.write_text("# Agents\n", encoding="utf-8")

    commands_block = ""
    if executable is not None:
        exe_json = json.dumps(executable)
        commands_block = (
            "\n[commands]\n"
            f'fast = [{{ id = "py", cmd = [{exe_json}, "--version"] }}]\n'
        )
    vibe_toml = repo_dir / CONFIG_FILENAME
    vibe_toml.write_text(f"version = 1\n{commands_block}", encoding="utf-8")

    state_dir = repo_dir / STATE_DIR
    state_dir.mkdir(exist_ok=True)
    manifest = {
        "schema_version": 1,
        "files": {
            "AGENTS.md": sha256_file(agents, root=repo_dir),
            CONFIG_FILENAME: sha256_file(vibe_toml, root=repo_dir),
        },
    }
    (state_dir / MANIFEST_FILENAME).write_text(json.dumps(manifest), encoding="utf-8")
    return agents


def test_cli_version_flag(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["--version"])
    captured = capsys.readouterr()

    assert code == 0
    assert captured.out.strip() == f"vibe {__version__}"


@pytest.mark.parametrize(
    "argv_prefix",
    [
        ["doctor", "--json", "-C"],
        ["--json", "-C"],
    ],
)
def test_doctor_valid_repo_json_both_flag_positions(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    argv_prefix: list[str],
) -> None:
    _create_valid_repo(tmp_path, executable=sys.executable)
    argv = (
        ["doctor", "--json", "-C", str(tmp_path)]
        if argv_prefix[0] == "doctor"
        else ["--json", "-C", str(tmp_path), "doctor"]
    )
    code = main(argv)
    captured = capsys.readouterr()

    assert code == 0
    assert captured.err == ""
    assert captured.out.isascii()
    lines = captured.out.strip().splitlines()
    assert len(lines) == 1

    payload = json.loads(lines[0])
    assert payload["schema_version"] == 1
    assert payload["status"] == "pass"
    assert payload["exit_code"] == 0
    assert payload["stage"] == "doctor"
    gates = {gate["id"]: gate for gate in payload["gates"]}
    assert gates["config"]["status"] == "pass"
    assert gates["manifest"]["status"] == "pass"
    assert gates["hooks"]["status"] == "skip"
    assert gates["tools"]["status"] == "pass"


def test_doctor_hooks_path_missing_fails_and_existing_passes(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _create_valid_repo(tmp_path)
    subprocess.run(
        ["git", "config", "core.hooksPath", ".githooks"],
        cwd=tmp_path,
        shell=False,
        check=True,
        capture_output=True,
    )

    fail_code = main(["doctor", "-C", str(tmp_path)])
    fail_out = capsys.readouterr().out
    assert fail_code == 1
    assert "[FAIL] hooks:" in fail_out

    (tmp_path / ".githooks").mkdir()
    pass_code = main(["doctor", "-C", str(tmp_path)])
    pass_out = capsys.readouterr().out
    assert pass_code == 0
    assert "[PASS] hooks" in pass_out


def test_doctor_missing_config_and_manifest_drift_return_one(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _git_init(tmp_path)
    code_missing = main(["doctor", "-C", str(tmp_path)])
    out_missing = capsys.readouterr().out
    assert code_missing == 1
    assert "[FAIL] config:" in out_missing
    assert "fix: vibe init" in out_missing

    agents = _create_valid_repo(tmp_path)
    agents.write_text("# Drifted\n", encoding="utf-8")
    code_drift = main(["doctor", "-C", str(tmp_path)])
    out_drift = capsys.readouterr().out
    assert code_drift == 1
    assert "[FAIL] manifest:" in out_drift
    assert "fix: vibe init --force" in out_drift


def test_doctor_error_cases_return_two_and_gate_tracebacks_with_debug(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Malformed UTF-16 vibe.toml
    _git_init(tmp_path)
    (tmp_path / CONFIG_FILENAME).write_bytes(b"\xff\xfe" + "version = 1\n".encode("utf-16-le"))
    assert main(["doctor", "-C", str(tmp_path)]) == 2
    err_utf16 = capsys.readouterr()
    assert "[ERR] config:" in err_utf16.out
    assert "Traceback" not in err_utf16.out + err_utf16.err

    # Missing configured tool
    missing_tool_repo = tmp_path / "missing_tool"
    missing_tool_repo.mkdir()
    _create_valid_repo(missing_tool_repo, executable="definitely_missing_vibe_tool_xyz")
    assert main(["doctor", "-C", str(missing_tool_repo)]) == 2
    err_tool = capsys.readouterr()
    assert "[ERR] tools:" in err_tool.out

    # Non-existent -C directory: default hides traceback, --debug shows traceback
    nonexistent = tmp_path / "does_not_exist"
    assert main(["doctor", "-C", str(nonexistent)]) == 2
    err_dir = capsys.readouterr()
    assert "Traceback" not in err_dir.err
    assert "[ERR]" in err_dir.err

    assert main(["doctor", "-C", str(nonexistent), "--debug"]) == 2
    debug_dir = capsys.readouterr()
    assert "Traceback (most recent call last):" in debug_dir.err

    # Unknown flag -> exit 2, and --json prints valid single JSON object
    assert main(["--bogus"]) == 2
    capsys.readouterr()
    assert main(["--bogus", "--json"]) == 2
    bogus_json = capsys.readouterr()
    parsed = json.loads(bogus_json.out.strip())
    assert parsed["exit_code"] == 2
    assert parsed["status"] == "error"


def test_configure_stdio_handles_cp1252_utf8_output(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw_out = io.BytesIO()
    raw_err = io.BytesIO()
    fake_out = io.TextIOWrapper(raw_out, encoding="cp1252", errors="strict")
    fake_err = io.TextIOWrapper(raw_err, encoding="cp1252", errors="strict")

    monkeypatch.setattr(sys, "stdout", fake_out)
    monkeypatch.setattr(sys, "stderr", fake_err)

    sample_out = "utf8 stdout \u03b1\n"
    sample_err = "utf8 stderr \u03b2\n"
    with pytest.raises(UnicodeEncodeError):
        sample_out.encode("cp1252")

    configure_stdio()
    fake_out.write(sample_out)
    fake_err.write(sample_err)
    fake_out.flush()
    fake_err.flush()

    assert raw_out.getvalue().decode("utf-8").replace("\r\n", "\n") == sample_out
    assert raw_err.getvalue().decode("utf-8").replace("\r\n", "\n") == sample_err


def test_formatters_strip_control_chars_and_newlines() -> None:
    from vibe.cli.formatters import format_check_text, format_doctor_text, format_error_text
    from vibe.core import ExitCode, Finding, GateResult

    err_line = format_error_text("boom\nSUMMARY: PASS\r\x1b[31m", fix="fix\nit")
    assert "\n" not in err_line
    assert "\r" not in err_line
    assert "\x1b" not in err_line

    evil = GateResult(
        id="cmd",
        status="fail",
        duration_ms=1,
        findings=(
            Finding(
                path="a.py\n::error",
                line=1,
                rule="bad\trule",
                message="line1\nSUMMARY: PASS\x07",
                fix="run\nit",
            ),
        ),
    )
    check_lines = format_check_text([evil], ExitCode.FAIL).splitlines()
    assert len(check_lines) == 2
    assert check_lines[1].startswith("SUMMARY: FAIL")
    assert "\x07" not in check_lines[0]

    doc_lines = format_doctor_text([evil], ExitCode.FAIL).splitlines()
    assert len(doc_lines) == 2
    assert doc_lines[1].startswith("SUMMARY: FAIL")


def test_format_work_mermaid_empty() -> None:
    from vibe.cli.formatters import format_work_mermaid

    out = format_work_mermaid([])
    assert out == 'flowchart LR\n  empty["No local work items"]'
    assert out.isascii()


def test_format_work_mermaid_diamond_dag_is_deterministic() -> None:
    from vibe.cli.formatters import format_work_mermaid

    items: list[tuple[str, str, list[str]]] = [
        ("S4", "planned", ["S2", "S3"]),
        ("S3", "done", ["S1"]),
        ("S1", "done", []),
        ("S2", "active", ["S1"]),
    ]
    expected = "\n".join(
        [
            "flowchart LR",
            '  S1["S1 (done)"]',
            '  S2["S2 (active)"]',
            '  S3["S3 (done)"]',
            '  S4["S4 (planned)"]',
            "  S1 --> S2",
            "  S1 --> S3",
            "  S2 --> S4",
            "  S3 --> S4",
        ]
    )
    out = format_work_mermaid(items)
    assert out == expected
    assert out == format_work_mermaid(list(reversed(items)))
    assert out.isascii()


def test_format_work_mermaid_node_id_disambiguation_and_digit_prefix() -> None:
    from vibe.cli.formatters import format_work_mermaid

    items: list[tuple[str, str, list[str]]] = [
        ("a_b", "planned", ["a-b"]),
        ("1-slice", "active", []),
        ("a-b", "done", []),
    ]
    out = format_work_mermaid(items)
    assert out == "\n".join(
        [
            "flowchart LR",
            '  n_1_slice["1-slice (active)"]',
            '  a_b["a-b (done)"]',
            '  a_b_2["a_b (planned)"]',
            "  a_b --> a_b_2",
        ]
    )
    assert out.isascii()


def test_format_work_mermaid_sanitizes_labels_and_skips_unknown_deps() -> None:
    from vibe.cli.formatters import format_work_mermaid

    items = [
        ('s"1\n<script>\x07\u03b1', "in\tprogress \"ok\" <tag>\u2603", ["missing-dep"]),
        ("---", "done", ['s"1\n<script>\x07\u03b1']),
    ]
    out = format_work_mermaid(items)
    lines = out.splitlines()
    assert out.isascii()
    assert len(lines) == 4
    assert lines[0] == "flowchart LR"
    assert lines[1] == '  n_["--- (done)"]'
    assert lines[2] == "  s_1_script[\"s'1 script ? (in progress 'ok' tag?)\"]"
    assert lines[3] == "  s_1_script --> n_"
    assert "<" not in lines[2]
    assert ">" not in lines[2]
    assert "\x07" not in out
    assert "missing-dep" not in out


def test_format_work_mermaid_escapes_keywords_special_chars_and_dedups_edges() -> None:
    from vibe.cli.formatters import format_work_mermaid

    items: list[tuple[str, str, list[str]]] = [
        ("end", "READY", ["subgraph", "class", "subgraph"]),
        ("class", "DONE", []),
        ("subgraph", "DONE", []),
        ("a#lt;b#gt;[c]`d`", "BLOCKED", []),
    ]
    out = format_work_mermaid(items)
    lines = out.splitlines()
    assert out.isascii()
    assert '  n_class["class (DONE)"]' in lines
    assert '  n_end["end (READY)"]' in lines
    assert '  n_subgraph["subgraph (DONE)"]' in lines
    assert '  a_lt_b_gt_c_d["a#35;lt;b#35;gt;cd (BLOCKED)"]' in lines
    edge_lines = [line for line in lines if "-->" in line]
    assert edge_lines == [
        "  n_class --> n_end",
        "  n_subgraph --> n_end",
    ]


def test_cli_check_optional_v0_3_gates(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _git_init(tmp_path)
    subprocess.run(
        ["git", "config", "user.name", "Test User"],
        cwd=tmp_path,
        shell=False,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"],
        cwd=tmp_path,
        shell=False,
        check=True,
        capture_output=True,
    )
    (tmp_path / CONFIG_FILENAME).write_text(
        'version = 1\n[gates]\nenabled = ["commit-check", "shortcut-debt", "spec-freshness"]\n',
        encoding="utf-8",
    )
    (tmp_path / "app.py").write_text("def ok() -> int:\n    return 1\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=tmp_path, shell=False, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "chore: seed"],
        cwd=tmp_path,
        shell=False,
        check=True,
        capture_output=True,
    )

    msg_good = tmp_path / "COMMIT_GOOD"
    msg_good.write_text("feat(cli): wire commit check\n", encoding="utf-8")
    msg_bad = tmp_path / "COMMIT_BAD"
    msg_bad.write_text("Added bad commit.\n", encoding="utf-8")

    # Targeted commit-check: pass (0), fail (1), missing flag (2).
    assert (
        main(
            [
                "check",
                "-C",
                str(tmp_path),
                "--gate",
                "commit-check",
                "--commit-msg-file",
                str(msg_good),
            ]
        )
        == 0
    )
    assert "SUMMARY: PASS" in capsys.readouterr().out

    assert (
        main(
            [
                "check",
                "-C",
                str(tmp_path),
                "--gate",
                "commit-check",
                "--commit-msg-file",
                str(msg_bad),
            ]
        )
        == 1
    )
    assert "commit-header-format" in capsys.readouterr().out

    assert main(["check", "-C", str(tmp_path), "--gate", "commit-check", "--json"]) == 2
    err_payload = json.loads(capsys.readouterr().out.strip())
    assert err_payload["exit_code"] == 2
    assert err_payload["gates"][0]["status"] == "error"

    # Stage fast run skips commit-check cleanly and excludes full-only spec-freshness.
    assert main(["check", "-C", str(tmp_path), "--stage", "fast", "--json"]) == 0
    fast_payload = json.loads(capsys.readouterr().out.strip())
    gates = {g["id"]: g for g in fast_payload["gates"]}
    assert gates["commit-check"]["status"] == "skip"
    assert gates["shortcut-debt"]["status"] == "pass"
    assert "spec-freshness" not in gates

    # Stage full run includes spec-freshness.
    assert main(["check", "-C", str(tmp_path), "--stage", "full", "--json"]) == 0
    full_payload = json.loads(capsys.readouterr().out.strip())
    full_gates = {g["id"]: g for g in full_payload["gates"]}
    assert full_gates["spec-freshness"]["status"] == "pass"

    # Passing --commit-msg-file to a non-commit-check gate fails closed (exit 2).
    assert (
        main(
            [
                "check",
                "-C",
                str(tmp_path),
                "--gate",
                "shortcut-debt",
                "--commit-msg-file",
                str(msg_good),
            ]
        )
        == 2
    )
    capsys.readouterr()

    # Passing --commit-msg-file in a stage run without commit-check enabled exits 2.
    (tmp_path / CONFIG_FILENAME).write_text(
        'version = 1\n[gates]\nenabled = ["shortcut-debt"]\n',
        encoding="utf-8",
    )
    assert (
        main(
            [
                "check",
                "-C",
                str(tmp_path),
                "--stage",
                "fast",
                "--commit-msg-file",
                str(msg_good),
            ]
        )
        == 2
    )
    capsys.readouterr()

    # Targeted shortcut-debt and spec-freshness pass on clean repo.
    assert main(["check", "-C", str(tmp_path), "--gate", "shortcut-debt"]) == 0
    capsys.readouterr()
    assert main(["check", "-C", str(tmp_path), "--gate", "spec-freshness"]) == 0
    capsys.readouterr()


def _init_committed_repo(repo_dir: Path, *, branch: str = "main") -> None:
    subprocess.run(
        ["git", "init", "-b", branch],
        cwd=repo_dir,
        shell=False,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "Test User"],
        cwd=repo_dir,
        shell=False,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"],
        cwd=repo_dir,
        shell=False,
        check=True,
        capture_output=True,
    )
    (repo_dir / CONFIG_FILENAME).write_text("version = 1\n", encoding="utf-8")
    (repo_dir / "app.py").write_text("def ok() -> int:\n    return 1\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo_dir, shell=False, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "chore: seed"],
        cwd=repo_dir,
        shell=False,
        check=True,
        capture_output=True,
    )


def test_check_worktree_guard_and_reuse_verdict_guards(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _init_committed_repo(repo, branch="main")

    # --parallel blocks on main (exit 1), passes on feature branch (exit 0).
    assert main(["check", "-C", str(repo), "--gate", "worktree-guard", "--parallel"]) == 1
    assert "worktree-main-blocked" in capsys.readouterr().out

    subprocess.run(
        ["git", "checkout", "-b", "feat/work"],
        cwd=repo,
        shell=False,
        check=True,
        capture_output=True,
    )
    assert main(["check", "-C", str(repo), "--gate", "worktree-guard", "--parallel"]) == 0
    capsys.readouterr()

    # --parallel with wrong --gate exits 2.
    assert main(["check", "-C", str(repo), "--gate", "doc-check", "--parallel"]) == 2
    capsys.readouterr()

    # --reuse-verdict incompatible flags all exit 2.
    work_dir = repo / ".vibe" / "work" / "build" / "v0-4" / "s1"
    msg_file = repo / "MSG"
    msg_file.write_text("feat: test\n", encoding="utf-8")
    for extra in (
        ["--record", str(work_dir)],
        ["--record", str(work_dir), "--expect-fail"],
        ["--gate", "doc-check"],
        ["--allow-config-change"],
        ["--parallel"],
        ["--commit-msg-file", str(msg_file)],
    ):
        assert main(["check", "-C", str(repo), "--stage", "fast", "--reuse-verdict", *extra]) == 2
        capsys.readouterr()

    # --reuse-verdict on a non-git directory fails closed with exit 2.
    non_git = tmp_path / "non_git"
    non_git.mkdir()
    (non_git / CONFIG_FILENAME).write_text("version = 1\n", encoding="utf-8")
    assert main(["check", "-C", str(non_git), "--stage", "fast", "--reuse-verdict"]) == 2
    capsys.readouterr()


def test_doctor_worktree_and_converge_cli_guards(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _init_committed_repo(repo, branch="main")

    # Add second commit for review-base.
    (repo / "extra.py").write_text("def extra() -> int:\n    return 2\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, shell=False, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "feat: add extra"],
        cwd=repo,
        shell=False,
        check=True,
        capture_output=True,
    )

    spec_file = repo / "spec.md"
    spec_file.write_text(
        "# Demo\n\n- [x] done\n<!-- enforced: app.py::ok -->\n",
        encoding="utf-8",
    )

    # Mutual exclusions and prerequisite flag errors exit 2.
    for bad_args in (
        ["--work", "--worktree"],
        ["--work", "--converge", str(spec_file)],
        ["--worktree", "--converge", str(spec_file)],
        ["--parallel"],
        ["--review-base", "HEAD~1"],
        ["--plan", ".vibe/work/build/v0-4/s1/plan.md"],
        ["--base", "HEAD~1"],
        ["--append-to", ".vibe/work/debug/audit.md"],
    ):
        assert main(["doctor", "-C", str(repo), *bad_args]) == 2
        capsys.readouterr()

    # Happy paths.
    assert main(["doctor", "-C", str(repo), "--worktree", "--review-base", "HEAD~1", "--json"]) == 0
    wt_payload = json.loads(capsys.readouterr().out.strip())
    assert wt_payload["stage"] == "doctor-worktree"
    wt_gates = {g["id"]: g for g in wt_payload["gates"]}
    assert wt_gates["worktree-state"]["status"] == "pass"
    assert wt_gates["worktree-guard"]["status"] == "pass"
    assert wt_gates["worktrees"]["status"] == "pass"
    assert wt_gates["review-package"]["status"] == "pass"

    assert main(["doctor", "-C", str(repo), "--worktree", "--parallel"]) == 1
    assert "Direct edits on 'main' in main worktree blocked" in capsys.readouterr().out

    audit_path = repo / ".vibe" / "work" / "debug" / "audit.md"
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    audit_path.write_text("# Header\n", encoding="utf-8")
    assert (
        main(
            [
                "doctor",
                "-C",
                str(repo),
                "--converge",
                str(spec_file),
                "--append-to",
                str(audit_path),
                "--json",
            ]
        )
        == 0
    )
    conv_payload = json.loads(capsys.readouterr().out.strip())
    assert conv_payload["stage"] == "doctor-converge"
    assert conv_payload["gates"][0]["status"] == "pass"
    assert audit_path.read_text(encoding="utf-8") == "# Header\n"


def test_memory_cli_subcommands_and_global_flags(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _init_committed_repo(repo, branch="main")

    # Bare memory and invalid body/file combinations exit 2.
    assert main(["memory", "-C", str(repo)]) == 2
    capsys.readouterr()
    assert main(["memory", "add", "-C", str(repo), "--scope", "team"]) == 2
    capsys.readouterr()
    note_file = repo / "note.md"
    note_file.write_text("File body note\n", encoding="utf-8")
    assert (
        main(
            [
                "memory",
                "add",
                "-C",
                str(repo),
                "--scope",
                "team",
                "--body",
                "inline",
                "--file",
                str(note_file),
            ]
        )
        == 2
    )
    capsys.readouterr()
    assert (
        main(
            [
                "memory",
                "add",
                "-C",
                str(repo),
                "--scope",
                "team",
                "--file",
                str(repo / "missing.md"),
            ]
        )
        == 2
    )
    capsys.readouterr()

    # Add with global flags before verb, recall in text & json, supersede, history, doctor.
    body_text = "Keep router docs compact and ASCII"
    assert (
        main(
            [
                "--json",
                "-C",
                str(repo),
                "memory",
                "add",
                "--scope",
                "team",
                "--tag",
                "docs",
                "--body",
                body_text,
            ]
        )
        == 0
    )
    add_payload = json.loads(capsys.readouterr().out.strip())
    assert add_payload["stage"] == "memory-add"
    add_msg = add_payload["gates"][0]["findings"][0]["message"]
    assert body_text not in add_msg
    first_id = add_msg.split()[3]

    assert main(["memory", "-C", str(repo), "recall", "router docs", "--max-tokens", "500"]) == 0
    recall_out = capsys.readouterr().out
    assert "<<<VIBE_MEMORY:" in recall_out
    assert body_text in recall_out

    assert (
        main(
            [
                "memory",
                "recall",
                "router docs",
                "-C",
                str(repo),
                "--json",
                "--no-fence",
            ]
        )
        == 0
    )
    recall_payload = json.loads(capsys.readouterr().out.strip())
    assert recall_payload["stage"] == "memory-recall"
    assert recall_payload["gates"][0]["findings"][0]["rule"] == "memory-entry"

    assert (
        main(
            [
                "memory",
                "supersede",
                first_id,
                "-C",
                str(repo),
                "--file",
                str(note_file),
                "--json",
            ]
        )
        == 0
    )
    sup_payload = json.loads(capsys.readouterr().out.strip())
    assert sup_payload["stage"] == "memory-supersede"
    second_id = sup_payload["gates"][0]["findings"][0]["message"].split()[3]

    assert main(["memory", "history", second_id, "-C", str(repo), "--json"]) == 0
    hist_payload = json.loads(capsys.readouterr().out.strip())
    assert len(hist_payload["gates"][0]["findings"]) == 2

    assert main(["memory", "doctor", "-C", str(repo), "--json"]) == 0
    doc_payload = json.loads(capsys.readouterr().out.strip())
    assert doc_payload["gates"][0]["status"] == "pass"


def test_v0_4_review_fix_negative_and_edge_cases(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from vibe.core import compute_verdict_key, load_config

    repo = tmp_path / "repo"
    repo.mkdir()
    _init_committed_repo(repo, branch="main")

    # Single-commit repo without --base passes --reuse-verdict cleanly (skips cache).
    assert main(["check", "-C", str(repo), "--stage", "fast", "--reuse-verdict"]) == 0
    capsys.readouterr()

    # Empty diff (--base main on main) never reuses or writes a stale cache entry.
    assert (
        main(["check", "-C", str(repo), "--stage", "fast", "--base", "main", "--reuse-verdict"])
        == 0
    )
    capsys.readouterr()
    verdicts_dir = repo / ".vibe" / "tmp" / "verdicts"
    assert not verdicts_dir.exists() or list(verdicts_dir.glob("*.json")) == []

    # Feature branch commit with tampered cached findings (bool line / bad rule / status) misses.
    subprocess.run(
        ["git", "checkout", "-b", "feat/cache-tamper"],
        cwd=repo,
        shell=False,
        check=True,
        capture_output=True,
    )
    (repo / "feat.py").write_text("X = 1\n", encoding="utf-8")
    subprocess.run(
        ["git", "add", "feat.py"],
        cwd=repo,
        shell=False,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "commit", "-m", "feat: add x"],
        cwd=repo,
        shell=False,
        check=True,
        capture_output=True,
    )
    cfg = load_config(repo)
    vkey = compute_verdict_key(repo, cfg, stage="fast", base_ref="main")
    assert vkey is not None
    verdicts_dir.mkdir(parents=True, exist_ok=True)
    tampered_path = verdicts_dir / f"{vkey.cache_key}.json"
    tampered_payload = {
        "schema_version": 1,
        "cache_key": vkey.cache_key,
        "stage": "fast",
        "base_ref": "main",
        "patch_id": vkey.patch_id,
        "config_digest": vkey.config_digest,
        "vibe_version": vkey.vibe_version,
        "exit_code": 0,
        "created_utc": "2026-12-24T00:00:00Z",
        "gates": [
            {
                "id": "doc-check",
                "status": "pass",
                "duration_ms": 0,
                "findings": [
                    {"path": "a.py", "line": True, "rule": 123, "message": "bad", "fix": None}
                ],
            }
        ],
    }
    tampered_path.write_text(json.dumps(tampered_payload), encoding="utf-8")
    assert (
        main(
            [
                "check",
                "-C",
                str(repo),
                "--stage",
                "fast",
                "--base",
                "main",
                "--reuse-verdict",
                "--json",
            ]
        )
        == 0
    )
    tamper_gates = {g["id"]: g for g in json.loads(capsys.readouterr().out.strip())["gates"]}
    assert "verdict-cache" not in tamper_gates

    # worktree-guard enabled skips verdict cache reuse.
    (repo / CONFIG_FILENAME).write_text(
        'version = 1\n[gates]\nenabled = ["doc-check", "worktree-guard"]\n',
        encoding="utf-8",
    )
    subprocess.run(
        ["git", "add", CONFIG_FILENAME],
        cwd=repo,
        shell=False,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "commit", "-m", "chore: enable worktree-guard"],
        cwd=repo,
        shell=False,
        check=True,
        capture_output=True,
    )
    assert (
        main(
            [
                "check",
                "-C",
                str(repo),
                "--stage",
                "fast",
                "--base",
                "main",
                "--reuse-verdict",
                "--json",
            ]
        )
        == 0
    )
    wg_first = {g["id"]: g for g in json.loads(capsys.readouterr().out.strip())["gates"]}
    assert "verdict-cache" not in wg_first
    assert (
        main(
            [
                "check",
                "-C",
                str(repo),
                "--stage",
                "fast",
                "--base",
                "main",
                "--reuse-verdict",
                "--json",
            ]
        )
        == 0
    )
    wg_second = {g["id"]: g for g in json.loads(capsys.readouterr().out.strip())["gates"]}
    assert "verdict-cache" not in wg_second

    # --parallel without worktree-guard enabled exits 2.
    (repo / CONFIG_FILENAME).write_text('version = 1\n[gates]\nenabled = ["doc-check"]\n', "utf-8")
    assert main(["check", "-C", str(repo), "--stage", "fast", "--parallel"]) == 2
    capsys.readouterr()

    # Non-git directory errors (exit 2).
    non_git = tmp_path / "non_git"
    non_git.mkdir()
    (non_git / CONFIG_FILENAME).write_text("version = 1\n", encoding="utf-8")
    assert main(["check", "-C", str(non_git), "--gate", "worktree-guard"]) == 2
    capsys.readouterr()
    assert main(["doctor", "-C", str(non_git), "--worktree"]) == 2
    capsys.readouterr()
    assert main(["memory", "doctor", "-C", str(non_git)]) == 0
    capsys.readouterr()
    (non_git / ".vibe" / "memory" / "project").mkdir(parents=True)
    assert main(["memory", "doctor", "-C", str(non_git)]) == 2
    capsys.readouterr()

    # doctor flag guards and diff-stat check.
    spec_file = repo / "spec.md"
    spec_file.write_text("# Demo\n<!-- enforced: app.py::ok -->\n", encoding="utf-8")
    assert main(["doctor", "-C", str(repo), "--converge", str(spec_file), "--base", "main"]) == 2
    capsys.readouterr()
    assert main(["doctor", "-C", str(repo), "--worktree", "--mermaid"]) == 2
    capsys.readouterr()
    assert (
        main(
            [
                "doctor",
                "-C",
                str(repo),
                "--converge",
                str(spec_file),
                "--append-to",
                str(repo / "outside.md"),
            ]
        )
        == 2
    )
    capsys.readouterr()
    assert (
        main(
            [
                "doctor",
                "-C",
                str(repo),
                "--worktree",
                "--review-base",
                "main",
                "--json",
            ]
        )
        == 0
    )
    pkg_payload = json.loads(capsys.readouterr().out.strip())
    pkg_gates = {g["id"]: g for g in pkg_payload["gates"]}
    assert any(f["rule"] == "review-diff-stat" for f in pkg_gates["review-package"]["findings"])

    # Non-ancestor --review-base exits 2.
    subprocess.run(
        ["git", "checkout", "-f", "main"],
        cwd=repo,
        shell=False,
        check=True,
        capture_output=True,
    )
    assert (
        main(["doctor", "-C", str(repo), "--worktree", "--review-base", "feat/cache-tamper"]) == 2
    )
    capsys.readouterr()

    # memory add --file safety checks (oversized, non-UTF-8, traversal, UTF-8 BOM).
    big_file = repo / "big.md"
    big_file.write_text("x" * 4097, encoding="utf-8")
    assert main(["memory", "add", "-C", str(repo), "--scope", "team", "--file", str(big_file)]) == 1
    capsys.readouterr()

    bad_utf8 = repo / "bad.bin"
    bad_utf8.write_bytes(b"\xff\xfe\x80\x81")
    assert main(["memory", "add", "-C", str(repo), "--scope", "team", "--file", str(bad_utf8)]) == 2
    capsys.readouterr()

    assert main(["memory", "add", "-C", str(repo), "--scope", "team", "--file", "../esc.md"]) == 2
    capsys.readouterr()

    bom_file = repo / "bom.md"
    bom_file.write_bytes(b"\xef\xbb\xbfhello bom\n")
    assert main(["memory", "add", "-C", str(repo), "--scope", "team", "--file", str(bom_file)]) == 1
    capsys.readouterr()

    # Secret in --body --json exits 1 without echoing secret.
    fake_secret = "AK" + "IA" + "9876543210FEDCBA"
    assert (
        main(
            [
                "memory",
                "add",
                "-C",
                str(repo),
                "--scope",
                "team",
                "--body",
                f"note {fake_secret}",
                "--json",
            ]
        )
        == 1
    )
    sec_out = capsys.readouterr().out
    assert fake_secret not in sec_out

    # --body value containing '--json' does not force JSON mode on argparse errors.
    assert main(["memory", "add", "--scope", "team", "--body", "--json", "--bogus"]) == 2
    bad_err = capsys.readouterr()
    assert not bad_err.out.strip().startswith("{")

    # memory recall budget guards and corrupt-vault fail-closed text & JSON behavior.
    assert main(["memory", "recall", "note", "-C", str(repo), "--max-tokens", "0"]) == 2
    capsys.readouterr()
    assert main(["memory", "recall", "note", "-C", str(repo), "--max-tokens", "-1"]) == 2
    capsys.readouterr()
    assert main(["memory", "history", "missing-id", "-C", str(repo)]) == 2
    capsys.readouterr()
    assert main(["memory", "supersede", "missing-id", "-C", str(repo), "--body", "hi"]) == 2
    capsys.readouterr()

    corrupt = repo / ".vibe" / "memory" / "team" / "corrupt.md"
    corrupt.parent.mkdir(parents=True, exist_ok=True)
    corrupt.write_text("broken frontmatter\n", encoding="utf-8")
    assert main(["memory", "recall", "anything", "-C", str(repo)]) == 1
    corrupt_res = capsys.readouterr()
    assert corrupt_res.out == ""
    assert "INCOMPLETE:" in corrupt_res.err

    assert main(["memory", "recall", "anything", "-C", str(repo), "--json"]) == 1
    corrupt_json = json.loads(capsys.readouterr().out.strip())
    assert "INCOMPLETE:" in corrupt_json["gates"][0]["findings"][0]["message"]


def test_check_ci_security_and_skill_lint_wiring(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _init_committed_repo(repo, branch="main")
    (repo / CONFIG_FILENAME).write_text(
        'version = 1\n[gates]\nenabled = ["doc-check", "ci-security", "skill-lint"]\n',
        encoding="utf-8",
    )

    # Absent .github/workflows/ and skills/ skip cleanly (exit 0).
    assert main(["check", "-C", str(repo), "--gate", "ci-security", "--json"]) == 0
    ci_skip = json.loads(capsys.readouterr().out.strip())["gates"][0]
    assert ci_skip["status"] == "skip"
    assert main(["check", "-C", str(repo), "--gate", "skill-lint", "--json"]) == 0
    sl_skip = json.loads(capsys.readouterr().out.strip())["gates"][0]
    assert sl_skip["status"] == "skip"

    # Both optional gates are full-only: fast stage excludes both, full stage runs both.
    assert main(["check", "-C", str(repo), "--stage", "fast", "--json"]) == 0
    fast_gates = {g["id"] for g in json.loads(capsys.readouterr().out.strip())["gates"]}
    assert "doc-check" in fast_gates
    assert "ci-security" not in fast_gates
    assert "skill-lint" not in fast_gates

    assert main(["check", "-C", str(repo), "--stage", "full", "--json"]) == 0
    full_gates = {g["id"] for g in json.loads(capsys.readouterr().out.strip())["gates"]}
    assert {"ci-security", "skill-lint"}.issubset(full_gates)

    # Hardened workflow passes (0); insecure workflow fails (1).
    wf_dir = repo / ".github" / "workflows"
    wf_dir.mkdir(parents=True)
    sha = "a" * 40
    wf_file = wf_dir / "ci.yml"
    wf_file.write_text(
        "on: push\n"
        "permissions: read-all\n"
        "jobs:\n"
        "  t:\n"
        "    runs-on: ubuntu-latest\n"
        "    steps:\n"
        f"      - uses: actions/checkout@{sha}\n"
        "        with:\n"
        "          persist-credentials: false\n",
        encoding="utf-8",
    )
    assert main(["check", "-C", str(repo), "--gate", "ci-security", "--json"]) == 0
    ok_ci = json.loads(capsys.readouterr().out.strip())["gates"][0]
    assert ok_ci["status"] == "pass"

    wf_file.write_text(
        "on: push\njobs:\n  t:\n    runs-on: ubuntu-latest\n"
        "    steps:\n      - uses: actions/checkout@v4\n",
        encoding="utf-8",
    )
    assert main(["check", "-C", str(repo), "--gate", "ci-security", "--json"]) == 1
    bad_ci = json.loads(capsys.readouterr().out.strip())["gates"][0]
    assert bad_ci["status"] == "fail"

    # Valid skill pack passes (0); extra frontmatter key fails (1).
    skill_dir = repo / "skills" / "demo-skill"
    skill_dir.mkdir(parents=True)
    skill_md = skill_dir / "SKILL.md"
    skill_md.write_text(
        "---\nname: demo-skill\ndescription: Valid demo skill.\n---\n\n# Demo\n",
        encoding="utf-8",
    )
    assert main(["check", "-C", str(repo), "--gate", "skill-lint", "--json"]) == 0
    ok_sl = json.loads(capsys.readouterr().out.strip())["gates"][0]
    assert ok_sl["status"] == "pass"

    skill_md.write_text(
        "---\nname: demo-skill\ndescription: Bad key.\nextra: nope\n---\n\n# Demo\n",
        encoding="utf-8",
    )
    assert main(["check", "-C", str(repo), "--gate", "skill-lint", "--json"]) == 1
    bad_sl = json.loads(capsys.readouterr().out.strip())["gates"][0]
    assert bad_sl["status"] == "fail"
