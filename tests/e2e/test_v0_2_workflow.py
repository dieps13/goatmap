"""End-to-end v0.2 workflow tests (plan DAG, init --local, and vibe map)."""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path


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


def _init_baseline_repo(repo_dir: Path) -> str:
    _git(repo_dir, "init")
    _git(repo_dir, "config", "user.name", "Vibe Test")
    _git(repo_dir, "config", "user.email", "vibe-test@example.invalid")
    _write_lf(repo_dir / "README.md", "# Demo\n")
    _git(repo_dir, "add", ".")
    _git(repo_dir, "commit", "-m", "chore: baseline")
    return _git(repo_dir, "rev-parse", "--short", "HEAD").stdout.strip()


def test_v0_2_dag_mermaid_and_overlap_and_cycle_e2e(tmp_path: Path) -> None:
    vibe_bin = _vibe_executable()
    _init_baseline_repo(tmp_path)

    s1_plan = tmp_path / ".vibe" / "work" / "build" / "v0-2" / "s1" / "plan.md"
    _write_lf(s1_plan, "# S1\n\n- **Depends-On:** none\n- **Owns:** src/a.py\n")
    s1_sha = hashlib.sha256(s1_plan.read_bytes()).hexdigest()[:8]
    _write_lf(
        tmp_path / "vibe.toml",
        "version = 1\n[commands]\nfast = []\nfull = []\n",
    )
    _git(tmp_path, "add", "vibe.toml")
    _git(tmp_path, "commit", "-m", "chore: add vibe.toml")
    commit_sha = _git(tmp_path, "rev-parse", "--short", "HEAD").stdout.strip()

    ev_proc = _run(
        [str(vibe_bin), "check", "--stage", "full", "--record", ".vibe/work/build/v0-2/s1"],
        cwd=tmp_path,
    )
    assert ev_proc.returncode == 0, ev_proc.stdout + ev_proc.stderr
    ev_dir = s1_plan.parent / "evidence"
    ev_files = sorted(ev_dir.glob("*_green.json"))
    assert ev_files
    ev_id = str(json.loads(ev_files[-1].read_text(encoding="utf-8"))["id"])
    _write_lf(
        s1_plan.parent / "runs" / "2026-12-23_solo.md",
        "\n".join(
            [
                "# Run",
                "- **Plan:** ../plan.md",
                f"- **Plan-SHA:** {s1_sha}",
                "- **Member:** test",
                "- **Actor:** solo",
                "- **Result:** pass",
                f"- **Commit:** {commit_sha}",
                "- **Checks:** full=0",
                f"- **Evidence:** {ev_id}",
                "",
            ]
        ),
    )
    _write_lf(
        tmp_path / ".vibe" / "work" / "build" / "v0-2" / "s2" / "plan.md",
        "# S2\n\n- **Depends-On:** build/v0-2/s1\n- **Owns:** src/b.py\n",
    )
    _write_lf(
        tmp_path / ".vibe" / "work" / "build" / "v0-2" / "s3" / "plan.md",
        "# S3\n\n- **Depends-On:** build/v0-2/s1\n- **Owns:** src/c.py\n",
    )
    _write_lf(
        tmp_path / ".vibe" / "work" / "build" / "v0-2" / "s4" / "plan.md",
        "# S4\n\n- **Depends-On:** build/v0-2/s2, build/v0-2/s3\n- **Owns:** src/d.py\n",
    )

    dag_proc = _run([str(vibe_bin), "doctor", "--work", "--json"], cwd=tmp_path)
    assert dag_proc.returncode == 0, dag_proc.stdout + dag_proc.stderr
    gates = {g["id"]: g for g in json.loads(dag_proc.stdout.strip())["gates"]}
    assert gates["build/v0-2/s1"]["status"] == "pass"
    assert gates["build/v0-2/s2"]["findings"][0]["rule"] == "work-ready"
    assert gates["build/v0-2/s3"]["findings"][0]["rule"] == "work-ready"
    assert gates["build/v0-2/s4"]["findings"][0]["rule"] == "work-blocked"

    mermaid_proc = _run([str(vibe_bin), "doctor", "--work", "--mermaid"], cwd=tmp_path)
    assert mermaid_proc.returncode == 0, mermaid_proc.stdout + mermaid_proc.stderr
    assert mermaid_proc.stdout.startswith("flowchart LR\n")
    assert "-->" in mermaid_proc.stdout

    # Overlapping Owns -> exit 1
    _write_lf(
        tmp_path / ".vibe" / "work" / "build" / "v0-2" / "s3" / "plan.md",
        "# S3\n\n- **Depends-On:** build/v0-2/s1\n- **Owns:** src/*.py\n",
    )
    overlap_proc = _run([str(vibe_bin), "doctor", "--work", "--json"], cwd=tmp_path)
    assert overlap_proc.returncode == 1
    overlap_gates = {g["id"]: g for g in json.loads(overlap_proc.stdout.strip())["gates"]}
    assert overlap_gates["build/v0-2/s2"]["findings"][0]["rule"] == "work-owns-overlap"

    # Cycle -> exit 2
    _write_lf(
        tmp_path / ".vibe" / "work" / "build" / "v0-2" / "s3" / "plan.md",
        "# S3\n\n- **Depends-On:** build/v0-2/s2\n",
    )
    _write_lf(
        tmp_path / ".vibe" / "work" / "build" / "v0-2" / "s2" / "plan.md",
        "# S2\n\n- **Depends-On:** build/v0-2/s3\n",
    )
    cycle_proc = _run([str(vibe_bin), "doctor", "--work"], cwd=tmp_path)
    assert cycle_proc.returncode == 2
    assert "work-dag-cycle" in cycle_proc.stderr

    # --mermaid without --work and --mermaid --json -> exit 2
    bad_mermaid = _run([str(vibe_bin), "doctor", "--mermaid"], cwd=tmp_path)
    assert bad_mermaid.returncode == 2
    assert "--mermaid requires --work" in bad_mermaid.stderr
    assert "Traceback" not in bad_mermaid.stderr

    bad_mermaid_json = _run(
        [str(vibe_bin), "doctor", "--work", "--mermaid", "--json"],
        cwd=tmp_path,
    )
    assert bad_mermaid_json.returncode == 2
    assert json.loads(bad_mermaid_json.stdout.strip())["exit_code"] == 2


def test_v0_2_init_local_worktree_and_hook_guard_e2e(tmp_path: Path) -> None:
    vibe_bin = _vibe_executable()
    main_repo = tmp_path / "main_repo"
    main_repo.mkdir()
    _init_baseline_repo(main_repo)

    # Incompatible flag combos -> exit 2
    bad_combo = _run([str(vibe_bin), "init", "--local", "--with-docs"], cwd=main_repo)
    assert bad_combo.returncode == 2
    assert not (main_repo / ".vibe").exists()
    bad_hooks_combo = _run([str(vibe_bin), "init", "--local", "--install-hooks"], cwd=main_repo)
    assert bad_hooks_combo.returncode == 2
    assert not (main_repo / ".vibe").exists()

    # Local attach keeps git status clean and doctor resolves .vibe/vibe.toml
    init_proc = _run([str(vibe_bin), "init", "--local"], cwd=main_repo)
    assert init_proc.returncode == 0, init_proc.stdout + init_proc.stderr
    assert (main_repo / ".vibe" / "vibe.toml").is_file()
    assert not (main_repo / "AGENTS.md").exists()
    assert not (main_repo / "vibe.toml").exists()
    assert _git(main_repo, "status", "--porcelain").stdout.strip() == ""

    doc_proc = _run([str(vibe_bin), "doctor", "--json"], cwd=main_repo)
    assert doc_proc.returncode == 0, doc_proc.stdout + doc_proc.stderr
    doc_payload = json.loads(doc_proc.stdout.strip())
    cfg_gate = next(g for g in doc_payload["gates"] if g["id"] == "config")
    assert cfg_gate["findings"][0]["path"] == ".vibe/vibe.toml"
    assert cfg_gate["findings"][0]["message"] == "loaded .vibe/vibe.toml"

    # Linked git worktree local attach leaves both trees clean
    wt_dir = tmp_path / "linked_wt"
    _git(main_repo, "worktree", "add", str(wt_dir), "-b", "feat/local")
    wt_init = _run([str(vibe_bin), "init", "--local"], cwd=wt_dir)
    assert wt_init.returncode == 0, wt_init.stdout + wt_init.stderr
    assert _git(wt_dir, "status", "--porcelain").stdout.strip() == ""
    assert _git(main_repo, "status", "--porcelain").stdout.strip() == ""

    # Existing core.hooksPath=.husky triggers hooks-conflict (exit 1)
    husky_repo = tmp_path / "husky_repo"
    husky_repo.mkdir()
    _init_baseline_repo(husky_repo)
    _git(husky_repo, "config", "core.hooksPath", ".husky")
    conflict_proc = _run([str(vibe_bin), "init", "--install-hooks", "--json"], cwd=husky_repo)
    assert conflict_proc.returncode == 1
    conflict_payload = json.loads(conflict_proc.stdout.strip())
    hooks_gate = next(g for g in conflict_payload["gates"] if g["id"] == "hooks")
    assert hooks_gate["findings"][0]["rule"] == "hooks-conflict"
    assert _git(husky_repo, "config", "--get", "core.hooksPath").stdout.strip() == ".husky"


def test_v0_2_map_multilang_budget_fence_and_errors_e2e(tmp_path: Path) -> None:
    vibe_bin = _vibe_executable()

    # Outside git repo -> exit 2 (no traceback, valid ASCII JSON with --json)
    non_git = _run([str(vibe_bin), "map"], cwd=tmp_path)
    assert non_git.returncode == 2
    assert "Traceback" not in non_git.stderr
    non_git_json = _run([str(vibe_bin), "map", "--json"], cwd=tmp_path)
    assert non_git_json.returncode == 2
    assert json.loads(non_git_json.stdout.strip())["exit_code"] == 2

    repo = tmp_path / "map_repo"
    repo.mkdir()
    _init_baseline_repo(repo)
    _write_lf(repo / "src" / "core" / "model.py", "class UserModel:\n    pass\n")
    _write_lf(repo / "misc" / "app.ts", "export function renderApp() {}\n")
    _write_lf(repo / "pkg" / "lib.go", "func LoadConfig() {}\n")
    _write_lf(repo / "rust" / "main.rs", "pub struct Engine {}\n")
    for idx in range(12):
        _write_lf(
            repo / "extra" / f"m{idx:02d}.py",
            f"def func_a_{idx}():\n    return {idx}\ndef func_b_{idx}():\n    return {idx}\n",
        )

    map_proc = _run([str(vibe_bin), "map"], cwd=repo)
    assert map_proc.returncode == 0, map_proc.stdout + map_proc.stderr
    lines = map_proc.stdout.strip().splitlines()
    assert lines[0].startswith("<<<VIBE_MAP:") and lines[0].endswith(">>>")
    assert lines[-1].startswith("<<<END_VIBE_MAP:") and lines[-1].endswith(">>>")
    open_nonce = lines[0].removeprefix("<<<VIBE_MAP:").removesuffix(">>>")
    close_nonce = lines[-1].removeprefix("<<<END_VIBE_MAP:").removesuffix(">>>")
    body_lines = lines[1:-1]
    body = "\n".join(body_lines)
    assert open_nonce == close_nonce
    assert open_nonce == hashlib.sha256(body.encode("utf-8")).hexdigest()[:12]
    assert len(body.encode("utf-8")) <= 2048
    assert body_lines[0].startswith("src/core/model.py:")
    assert any(line.startswith("misc/app.ts: renderApp") for line in body_lines)
    assert any(line.startswith("pkg/lib.go: LoadConfig") for line in body_lines)
    assert any(line.startswith("rust/main.rs: Engine") for line in body_lines)
    extra_lines = [line for line in body_lines if line.startswith("extra/m")]
    assert extra_lines and all("func_b_" not in line for line in extra_lines)

    no_fence = _run([str(vibe_bin), "map", "--no-fence"], cwd=repo)
    assert no_fence.returncode == 0, no_fence.stdout + no_fence.stderr
    assert "<<<VIBE_MAP:" not in no_fence.stdout

    json_proc = _run([str(vibe_bin), "map", "--budget", "256", "--json"], cwd=repo)
    assert json_proc.returncode == 0, json_proc.stdout + json_proc.stderr
    assert json_proc.stdout.isascii()
    payload = json.loads(json_proc.stdout.strip())
    assert payload["stage"] == "map"
    assert payload["budget_bytes"] == 256
    assert payload["truncated"] is True

    bad_budget = _run([str(vibe_bin), "map", "--budget", "64"], cwd=repo)
    assert bad_budget.returncode == 2
    assert "Traceback" not in bad_budget.stderr
    huge_budget = _run([str(vibe_bin), "map", "--budget", "999999"], cwd=repo)
    assert huge_budget.returncode == 2
