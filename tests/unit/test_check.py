"""CLI and runner tests for `vibe check` across all 5 core gates."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from vibe.cli import main
from vibe.core import CONFIG_FILENAME, STATE_DIR


def _git_init(repo_dir: Path) -> None:
    subprocess.run(["git", "init"], cwd=repo_dir, shell=False, check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"],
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


def _git_commit_all(repo_dir: Path, message: str) -> None:
    subprocess.run(["git", "add", "-A"], cwd=repo_dir, shell=False, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", message],
        cwd=repo_dir,
        shell=False,
        check=True,
        capture_output=True,
    )


def test_check_clean_initialized_repo_fast_full_and_json(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _git_init(tmp_path)
    assert main(["init", "-C", str(tmp_path)]) == 0
    capsys.readouterr()

    fast_code = main(["check", "--stage", "fast", "-C", str(tmp_path)])
    fast_out = capsys.readouterr().out
    assert fast_code == 0
    assert "[PASS] doc-check" in fast_out
    assert "[PASS] safety-scan" in fast_out
    assert "[PASS] floor-guard" in fast_out
    assert "[PASS] config-protection" in fast_out
    assert "custom-checks" not in fast_out
    assert "SUMMARY: PASS" in fast_out

    full_code = main(["check", "--stage", "full", "--json", "-C", str(tmp_path)])
    captured = capsys.readouterr()
    assert full_code == 0
    assert captured.err == ""
    assert captured.out.isascii()

    lines = captured.out.strip().splitlines()
    assert len(lines) == 1
    payload = json.loads(lines[0])
    assert payload["schema_version"] == 1
    assert payload["status"] == "pass"
    assert payload["exit_code"] == 0
    assert payload["stage"] == "full"
    gates = {gate["id"]: gate for gate in payload["gates"]}
    for gate_id in (
        "doc-check",
        "safety-scan",
        "floor-guard",
        "config-protection",
        "custom-checks",
    ):
        assert gates[gate_id]["status"] == "pass"


def test_check_gate_filter_runs_only_requested_gate(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _git_init(tmp_path)
    assert main(["init", "-C", str(tmp_path)]) == 0
    capsys.readouterr()

    code = main(["check", "--gate", "custom-checks", "--json", "-C", str(tmp_path)])
    payload = json.loads(capsys.readouterr().out.strip())
    assert code == 0
    assert [gate["id"] for gate in payload["gates"]] == ["custom-checks"]


def test_check_reports_doc_and_safety_failures_without_leaking_secrets(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _git_init(tmp_path)
    assert main(["init", "-C", str(tmp_path)]) == 0
    capsys.readouterr()

    (tmp_path / "README.md").write_text("[Broken](missing.md)\n", encoding="utf-8")
    synthetic_aws = "AKIA" + "0123456789ABCDEF"
    (tmp_path / "config.py").write_text(f'TOKEN = "{synthetic_aws}"\n', encoding="utf-8")

    text_code = main(["check", "-C", str(tmp_path)])
    text_out = capsys.readouterr().out
    assert text_code == 1
    assert "[FAIL] doc-check README.md:1 | broken-link" in text_out
    assert "[FAIL] safety-scan config.py:1 | secret-aws-key" in text_out
    assert "SUMMARY: FAIL" in text_out
    assert synthetic_aws not in text_out

    json_code = main(["check", "--json", "-C", str(tmp_path)])
    json_out = capsys.readouterr().out
    assert json_code == 1
    assert synthetic_aws not in json_out
    payload = json.loads(json_out.strip())
    assert payload["exit_code"] == 1
    assert payload["status"] == "fail"


def test_check_blocks_simulated_agent_cheats_and_allows_config_override(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _git_init(tmp_path)
    assert main(["init", "-C", str(tmp_path)]) == 0
    capsys.readouterr()

    test_file = tmp_path / "tests" / "test_sample.py"
    test_file.parent.mkdir(parents=True)
    test_file.write_text(
        "def test_ok():\n    assert 1 == 1\n    assert 2 == 2\n",
        encoding="utf-8",
    )
    _git_commit_all(tmp_path, "baseline")

    # Inject suppression, reduce assertion, modify protected config, and add failing custom check
    suppression = "#" + " noqa"
    test_file.write_text(
        f"def test_ok():\n    x = 1  {suppression}\n    assert x == 1\n",
        encoding="utf-8",
    )
    cfg_path = tmp_path / CONFIG_FILENAME
    cfg_path.write_text(
        cfg_path.read_text(encoding="utf-8") + "\n# weakened\n",
        encoding="utf-8",
    )
    checks_dir = tmp_path / STATE_DIR / "checks"
    checks_dir.mkdir(parents=True)
    (checks_dir / "01_fail.py").write_text("raise SystemExit(1)\n", encoding="utf-8")

    fast_code = main(["check", "--stage", "fast", "--json", "-C", str(tmp_path)])
    fast_payload = json.loads(capsys.readouterr().out.strip())
    assert fast_code == 1
    fast_gates = {gate["id"]: gate for gate in fast_payload["gates"]}
    floor_rules = {item["rule"] for item in fast_gates["floor-guard"]["findings"]}
    assert "new-suppression" in floor_rules
    assert "reduced-assertions" in floor_rules
    assert fast_gates["config-protection"]["status"] == "fail"
    assert "custom-checks" not in fast_gates

    full_code = main(["check", "--stage", "full", "--json", "-C", str(tmp_path)])
    full_payload = json.loads(capsys.readouterr().out.strip())
    assert full_code == 1
    full_gates = {gate["id"]: gate for gate in full_payload["gates"]}
    assert full_gates["custom-checks"]["status"] == "fail"

    override_code = main(
        ["check", "--gate", "config-protection", "--allow-config-change", "-C", str(tmp_path)]
    )
    capsys.readouterr()
    assert override_code == 0


def test_check_missing_config_exits_one_and_error_cases_exit_two(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _git_init(tmp_path)
    missing_code = main(["check", "-C", str(tmp_path)])
    missing_err = capsys.readouterr().err
    assert missing_code == 1
    assert "fix: vibe init" in missing_err

    assert main(["init", "-C", str(tmp_path)]) == 0
    capsys.readouterr()

    assert main(["check", "--gate", "bogus", "-C", str(tmp_path)]) == 2
    assert "[ERR]" in capsys.readouterr().err

    assert main(["check", "--base", "nonexistent-ref", "-C", str(tmp_path)]) == 2
    assert "[ERR]" in capsys.readouterr().out

    (tmp_path / CONFIG_FILENAME).write_text(
        'version = 1\n[gates]\nenabled = ["unknown-gate"]\n',
        encoding="utf-8",
    )
    assert main(["check", "-C", str(tmp_path)]) == 2
    assert "[ERR]" in capsys.readouterr().err

    (tmp_path / CONFIG_FILENAME).write_text("version = [broken", encoding="utf-8")
    assert main(["check", "-C", str(tmp_path)]) == 2
    assert "[ERR]" in capsys.readouterr().err

    assert main(["check", "-C", str(tmp_path / "does-not-exist")]) == 2
    assert "[ERR]" in capsys.readouterr().err


def test_check_runs_configured_commands_and_gate_filter(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _git_init(tmp_path)
    assert main(["init", "-C", str(tmp_path)]) == 0
    capsys.readouterr()

    py_json = json.dumps(sys.executable)
    cfg_path = tmp_path / CONFIG_FILENAME
    base_cfg = cfg_path.read_text(encoding="utf-8").split("[commands]")[0]
    cfg_path.write_text(
        base_cfg
        + "[commands]\n"
        + f'fast = [{{ id = "fast-ok", cmd = [{py_json}, "-c", "raise SystemExit(0)"] }}]\n'
        + f'full = [{{ id = "full-ok", cmd = [{py_json}, "-c", "raise SystemExit(0)"] }}]\n',
        encoding="utf-8",
    )

    fast_code = main(["check", "--stage", "fast", "--json", "-C", str(tmp_path)])
    fast_payload = json.loads(capsys.readouterr().out.strip())
    assert fast_code == 0
    fast_ids = {gate["id"] for gate in fast_payload["gates"]}
    assert "fast-ok" in fast_ids
    assert "full-ok" not in fast_ids

    full_code = main(["check", "--stage", "full", "--json", "-C", str(tmp_path)])
    full_payload = json.loads(capsys.readouterr().out.strip())
    assert full_code == 0
    full_ids = {gate["id"] for gate in full_payload["gates"]}
    assert "fast-ok" in full_ids
    assert "full-ok" in full_ids

    single_code = main(["check", "--gate", "full-ok", "--json", "-C", str(tmp_path)])
    single_payload = json.loads(capsys.readouterr().out.strip())
    assert single_code == 0
    assert [gate["id"] for gate in single_payload["gates"]] == ["full-ok"]

    cfg_path.write_text(
        base_cfg
        + "[commands]\n"
        + f'fast = [{{ id = "fail-cmd", cmd = [{py_json}, "-c", "raise SystemExit(1)"] }}]\n'
        + 'full = [{ id = "missing-cmd", cmd = ["definitely_missing_vibe_tool_xyz_123"] }]\n',
        encoding="utf-8",
    )
    assert main(["check", "--gate", "fail-cmd", "-C", str(tmp_path)]) == 1
    assert "[FAIL] fail-cmd" in capsys.readouterr().out

    assert main(["check", "--gate", "missing-cmd", "-C", str(tmp_path)]) == 2
    err_out = capsys.readouterr().out
    assert "[ERR] missing-cmd" in err_out
    assert "SUMMARY: ERROR" in err_out
