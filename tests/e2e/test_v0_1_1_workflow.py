"""End-to-end v0.1.1 audit-and-fix workflow test on an isolated repository."""

import json
import os
import subprocess
import sys
from pathlib import Path

_TSV_HEADER = "id\tseverity\tsource\tlocation\tsummary\tdecision\treason\tevidence\tcommit"


def _vibe_executable() -> Path:
    name = "vibe.exe" if os.name == "nt" else "vibe"
    candidate = Path(sys.executable).parent / name
    assert candidate.is_file(), f"Expected installed CLI at {candidate}"
    return candidate


def _run(cmd: list[str], *, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=cwd,
        shell=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
        stdin=subprocess.DEVNULL,
    )


def _git(repo_dir: Path, *args: str) -> subprocess.CompletedProcess[str]:
    proc = _run(["git", *args], cwd=repo_dir)
    assert proc.returncode == 0, f"git {' '.join(args)} failed: {proc.stderr or proc.stdout}"
    return proc


def _write_lf(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.replace("\r\n", "\n"), encoding="utf-8", newline="\n")


def _write_findings(debug_dir: Path, rows: list[str]) -> Path:
    tsv_path = debug_dir / "findings.tsv"
    _write_lf(tsv_path, "\n".join([_TSV_HEADER, *rows]) + "\n")
    return tsv_path


def _evidence_ids(debug_dir: Path, kind: str) -> list[str]:
    ev_dir = debug_dir / "evidence"
    ids: list[str] = []
    for path in sorted(ev_dir.glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        if payload.get("kind") == kind:
            ids.append(str(payload["id"]))
    return ids


def test_v0_1_1_audit_and_fix_end_to_end_workflow(tmp_path: Path) -> None:
    vibe_bin = _vibe_executable()
    _git(tmp_path, "init")
    _git(tmp_path, "config", "user.name", "Vibe Test")
    _git(tmp_path, "config", "user.email", "vibe-test@example.invalid")

    init_proc = _run([str(vibe_bin), "init"], cwd=tmp_path)
    assert init_proc.returncode == 0, init_proc.stdout + init_proc.stderr

    _write_lf(
        tmp_path / "vibe.toml",
        "\n".join(
            [
                "version = 1",
                "",
                "[repo]",
                "router_max_lines = 200",
                "router_max_bytes = 20000",
                "",
                "[paths]",
                'routers = ["AGENTS.md"]',
                'decisions_dir = "docs/decisions"',
                'specs_dir = "docs/specs"',
                'rfcs_dir = "docs/rfcs"',
                "",
                "[gates]",
                'enabled = ["doc-check", "safety-scan", "floor-guard", "config-protection", '
                '"custom-checks"]',
                'protected_configs = ["vibe.toml", ".githooks/*", "tach.toml", "pyproject.toml"]',
                "floor_patterns = []",
                "",
                "[commands]",
                "fast = []",
                "full = []",
                "",
            ]
        ),
    )
    _write_lf(tmp_path / "README.md", "# Sample\n")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-m", "chore: baseline repository")

    debug_rel = ".vibe/work/debug/2026-12-23-audit"
    debug_dir = tmp_path / debug_rel

    # 1. Inject violation and capture red reproduction proof (--expect-fail -> exit 0)
    _write_lf(tmp_path / "README.md", "# Sample\n\nSee [Broken](missing.md).\n")
    red_proc = _run(
        [str(vibe_bin), "check", "--stage", "fast", "--record", debug_rel, "--expect-fail"],
        cwd=tmp_path,
    )
    assert red_proc.returncode == 0, red_proc.stdout + red_proc.stderr
    red_ids = _evidence_ids(debug_dir, "red")
    assert len(red_ids) == 1
    red_id = red_ids[0]

    # 2. Record HIGH finding as open -> doctor --work exits 1 (triage-open)
    _write_findings(
        debug_dir,
        [f"F1\tHIGH\taudit\tREADME.md:3\tbroken link\topen\t\t{red_id}\t"],
    )
    open_proc = _run([str(vibe_bin), "doctor", "--work", "--json"], cwd=tmp_path)
    assert open_proc.returncode == 1, open_proc.stdout + open_proc.stderr
    open_payload = json.loads(open_proc.stdout.strip())
    open_gates = {g["id"]: g for g in open_payload["gates"]}
    assert open_gates["debug/2026-12-23-audit"]["findings"][0]["rule"] == "triage-open"

    # 3. Flip HIGH to fixed with red evidence only -> exit 1 (triage-missing-evidence)
    _write_findings(
        debug_dir,
        [f"F1\tHIGH\taudit\tREADME.md:3\tbroken link\tfixed\t\t{red_id}\t"],
    )
    red_only_proc = _run([str(vibe_bin), "doctor", "--work", "--json"], cwd=tmp_path)
    assert red_only_proc.returncode == 1, red_only_proc.stdout + red_only_proc.stderr
    red_only_payload = json.loads(red_only_proc.stdout.strip())
    red_only_gates = {g["id"]: g for g in red_only_payload["gates"]}
    assert (
        red_only_gates["debug/2026-12-23-audit"]["findings"][0]["rule"]
        == "triage-missing-evidence"
    )

    # 4. Fix violation and capture green verification proof
    _write_lf(tmp_path / "README.md", "# Sample\n\nAll links valid.\n")
    green_proc = _run(
        [str(vibe_bin), "check", "--stage", "full", "--record", debug_rel],
        cwd=tmp_path,
    )
    assert green_proc.returncode == 0, green_proc.stdout + green_proc.stderr
    green_ids = _evidence_ids(debug_dir, "green")
    assert len(green_ids) == 1
    green_id = green_ids[0]

    # 5. Update findings.tsv with fixed (red, green) and deferred LOW (escaped reason) -> DONE
    _write_findings(
        debug_dir,
        [
            f"F1\tHIGH\taudit\tREADME.md:3\tbroken link\tfixed\t\t{red_id}, {green_id}\t",
            "F2\tLOW\taudit\tREADME.md:1\tstyle note\tdeferred\t'-defer\t\t",
        ],
    )
    done_proc = _run([str(vibe_bin), "doctor", "--work", "--json"], cwd=tmp_path)
    assert done_proc.returncode == 0, done_proc.stdout + done_proc.stderr
    done_payload = json.loads(done_proc.stdout.strip())
    done_gates = {g["id"]: g for g in done_payload["gates"]}
    assert done_gates["debug/2026-12-23-audit"]["status"] == "pass"
    assert "DONE (" in done_gates["debug/2026-12-23-audit"]["findings"][0]["message"]

    # 6. Commit fix, record commit SHA, add unrelated commit -> still DONE (exit 0)
    _git(tmp_path, "add", "README.md")
    _git(tmp_path, "commit", "-m", "fix: repair README link")
    fix_sha = _git(tmp_path, "rev-parse", "--short", "HEAD").stdout.strip()
    _write_findings(
        debug_dir,
        [
            f"F1\tHIGH\taudit\tREADME.md:3\tbroken link\tfixed\t\t{red_id}, {green_id}\t{fix_sha}",
            "F2\tLOW\taudit\tREADME.md:1\tstyle note\tdeferred\t'-defer\t\t",
        ],
    )
    _write_lf(tmp_path / "NOTES.md", "Unrelated follow-up.\n")
    _git(tmp_path, "add", "NOTES.md")
    _git(tmp_path, "commit", "-m", "chore: unrelated follow-up")

    committed_proc = _run([str(vibe_bin), "doctor", "--work"], cwd=tmp_path)
    assert committed_proc.returncode == 0, committed_proc.stdout + committed_proc.stderr
    assert "[PASS] debug/2026-12-23-audit: DONE" in committed_proc.stdout

    # 7. Tamper green log -> exit 1 (evidence-tampered)
    _write_lf(debug_dir / "evidence" / f"{green_id}.log", "tampered output\n")
    tampered_proc = _run([str(vibe_bin), "doctor", "--work", "--json"], cwd=tmp_path)
    assert tampered_proc.returncode == 1, tampered_proc.stdout + tampered_proc.stderr
    tampered_payload = json.loads(tampered_proc.stdout.strip())
    tampered_gates = {g["id"]: g for g in tampered_payload["gates"]}
    assert (
        tampered_gates["debug/2026-12-23-audit"]["findings"][0]["rule"] == "evidence-tampered"
    )
