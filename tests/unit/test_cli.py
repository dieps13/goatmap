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
