"""End-to-end v0.4 workflow tests across all four promoted RFCs."""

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


def _isolated_git_env() -> dict[str, str]:
    env = dict(os.environ)
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    env["GIT_CONFIG_GLOBAL"] = os.devnull
    return env


def _run(
    cmd: list[str],
    *,
    cwd: Path,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=cwd,
        env=env if env is not None else _isolated_git_env(),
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


def _init_repo(repo_dir: Path) -> None:
    _git(repo_dir, "init", "-b", "main")
    _git(repo_dir, "config", "user.name", "Vibe Test")
    _git(repo_dir, "config", "user.email", "vibe-test@example.invalid")
    _git(repo_dir, "config", "--local", "core.autocrlf", "false")


def test_v0_4_worktree_guard_and_doctor_worktree_e2e(tmp_path: Path) -> None:
    vibe_bin = _vibe_executable()
    repo = tmp_path / "repo"
    repo.mkdir()
    _init_repo(repo)

    init_proc = _run([str(vibe_bin), "init"], cwd=repo)
    assert init_proc.returncode == 0, init_proc.stdout + init_proc.stderr
    _write_lf(repo / "app.py", "def ok() -> int:\n    return 1\n")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "chore: seed repo")

    # Solo edit (<= 2 dirty files) on main passes worktree-guard.
    _write_lf(repo / "note1.txt", "one\n")
    _write_lf(repo / "note2.txt", "two\n")
    solo_proc = _run(
        [str(vibe_bin), "check", "-C", str(repo), "--gate", "worktree-guard"],
        cwd=repo,
    )
    assert solo_proc.returncode == 0, solo_proc.stdout + solo_proc.stderr

    # Adding a 3rd dirty file or passing --parallel blocks on main (exit 1).
    _write_lf(repo / "note3.txt", "three\n")
    large_proc = _run(
        [str(vibe_bin), "check", "-C", str(repo), "--gate", "worktree-guard"],
        cwd=repo,
    )
    assert large_proc.returncode == 1
    assert "worktree-main-blocked" in large_proc.stdout

    parallel_main = _run(
        [str(vibe_bin), "check", "-C", str(repo), "--gate", "worktree-guard", "--parallel"],
        cwd=repo,
    )
    assert parallel_main.returncode == 1
    assert "worktree-main-blocked" in parallel_main.stdout

    for name in ("note1.txt", "note2.txt", "note3.txt"):
        (repo / name).unlink()

    # Create a real linked worktree on a feature branch.
    wt_dir = tmp_path / "linked-wt"
    _git(repo, "worktree", "add", str(wt_dir), "-b", "feat/wt")
    _write_lf(wt_dir / "feature.py", "def feat() -> int:\n    return 2\n")
    _git(wt_dir, "add", "feature.py")
    _git(wt_dir, "commit", "-m", "feat: add feature")

    wt_guard = _run(
        [str(vibe_bin), "check", "-C", str(wt_dir), "--gate", "worktree-guard", "--parallel"],
        cwd=wt_dir,
    )
    assert wt_guard.returncode == 0, wt_guard.stdout + wt_guard.stderr

    wt_doc = _run(
        [
            str(vibe_bin),
            "doctor",
            "-C",
            str(wt_dir),
            "--worktree",
            "--parallel",
            "--review-base",
            "main",
            "--json",
        ],
        cwd=wt_dir,
    )
    assert wt_doc.returncode == 0, wt_doc.stdout + wt_doc.stderr
    payload = json.loads(wt_doc.stdout.strip())
    gates = {g["id"]: g for g in payload["gates"]}
    assert gates["worktree-state"]["status"] == "pass"
    assert "linked=True" in gates["worktree-state"]["findings"][0]["message"]
    assert gates["worktree-guard"]["status"] == "pass"
    assert len(gates["worktrees"]["findings"]) == 2
    assert gates["review-package"]["status"] == "pass"
    review_files = {
        f["path"] for f in gates["review-package"]["findings"] if f["rule"] == "review-file"
    }
    assert review_files == {"feature.py"}
    assert any(f["rule"] == "review-diff-stat" for f in gates["review-package"]["findings"])

    bad_base = _run(
        [
            str(vibe_bin),
            "doctor",
            "-C",
            str(wt_dir),
            "--worktree",
            "--review-base",
            "refs/heads/does-not-exist",
        ],
        cwd=wt_dir,
    )
    assert bad_base.returncode == 2


def test_v0_4_reuse_verdict_rebase_hit_and_invalidation_e2e(tmp_path: Path) -> None:
    vibe_bin = _vibe_executable()
    repo = tmp_path / "repo"
    repo.mkdir()
    _init_repo(repo)

    init_proc = _run([str(vibe_bin), "init"], cwd=repo)
    assert init_proc.returncode == 0, init_proc.stdout + init_proc.stderr
    _write_lf(repo / "base.py", "BASE = 1\n")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "chore: base")

    _git(repo, "checkout", "-b", "feat/cache")
    _write_lf(repo / "feature.py", "def value() -> int:\n    return 42\n")
    _git(repo, "add", "feature.py")
    _git(repo, "commit", "-m", "feat: add value")

    # First run misses cache and stores passing verdict.
    first = _run(
        [
            str(vibe_bin),
            "check",
            "-C",
            str(repo),
            "--stage",
            "fast",
            "--base",
            "main",
            "--reuse-verdict",
            "--json",
        ],
        cwd=repo,
    )
    assert first.returncode == 0, first.stdout + first.stderr
    first_gates = {g["id"]: g for g in json.loads(first.stdout.strip())["gates"]}
    assert "verdict-cache" not in first_gates

    # Advance main and rebase feat/cache onto main with identical patch and config.
    _git(repo, "checkout", "main")
    _write_lf(repo / "upstream.py", "UPSTREAM = 2\n")
    _git(repo, "add", "upstream.py")
    _git(repo, "commit", "-m", "chore: advance main")
    _git(repo, "checkout", "feat/cache")
    _git(repo, "rebase", "main")

    second = _run(
        [
            str(vibe_bin),
            "check",
            "-C",
            str(repo),
            "--stage",
            "fast",
            "--base",
            "main",
            "--reuse-verdict",
            "--json",
        ],
        cwd=repo,
    )
    assert second.returncode == 0, second.stdout + second.stderr
    second_gates = {g["id"]: g for g in json.loads(second.stdout.strip())["gates"]}
    assert "verdict-cache" in second_gates
    assert second_gates["verdict-cache"]["findings"][0]["rule"] == "verdict-reused"

    # Dirty tree misses cache.
    _write_lf(repo / "scratch.txt", "dirty\n")
    dirty = _run(
        [
            str(vibe_bin),
            "check",
            "-C",
            str(repo),
            "--stage",
            "fast",
            "--base",
            "main",
            "--reuse-verdict",
            "--json",
        ],
        cwd=repo,
    )
    assert dirty.returncode == 0, dirty.stdout + dirty.stderr
    dirty_gates = {g["id"]: g for g in json.loads(dirty.stdout.strip())["gates"]}
    assert "verdict-cache" not in dirty_gates
    (repo / "scratch.txt").unlink()

    # Mutated vibe.toml misses cache (and config-protection fails exit 1).
    orig_toml = (repo / "vibe.toml").read_text(encoding="utf-8")
    _write_lf(repo / "vibe.toml", orig_toml + "\n# changed\n")
    cfg_miss = _run(
        [
            str(vibe_bin),
            "check",
            "-C",
            str(repo),
            "--stage",
            "fast",
            "--base",
            "main",
            "--reuse-verdict",
            "--json",
        ],
        cwd=repo,
    )
    assert cfg_miss.returncode == 1
    cfg_gates = {g["id"]: g for g in json.loads(cfg_miss.stdout.strip())["gates"]}
    assert "verdict-cache" not in cfg_gates

    # --reuse-verdict with --record exits 2.
    bad = _run(
        [
            str(vibe_bin),
            "check",
            "-C",
            str(repo),
            "--stage",
            "fast",
            "--reuse-verdict",
            "--record",
            str(repo / ".vibe" / "work" / "build" / "v0-4" / "s2"),
        ],
        cwd=repo,
    )
    assert bad.returncode == 2


def test_v0_4_memory_vault_workflow_e2e(tmp_path: Path) -> None:
    vibe_bin = _vibe_executable()
    repo = tmp_path / "repo"
    repo.mkdir()
    _init_repo(repo)
    init_proc = _run([str(vibe_bin), "init"], cwd=repo)
    assert init_proc.returncode == 0, init_proc.stdout + init_proc.stderr

    # project scope refuses writes when .vibe/memory/project/ is not gitignored.
    unignored = _run(
        [
            str(vibe_bin),
            "memory",
            "add",
            "-C",
            str(repo),
            "--scope",
            "project",
            "--body",
            "Use pytest for unit tests",
        ],
        cwd=repo,
    )
    assert unignored.returncode == 1

    _write_lf(repo / ".gitignore", ".vibe/memory/project/\n")
    note_body = "Prefer stdlib dataclasses for core models"
    add_proc = _run(
        [
            str(vibe_bin),
            "memory",
            "add",
            "-C",
            str(repo),
            "--scope",
            "project",
            "--tag",
            "core",
            "--body",
            note_body,
            "--json",
        ],
        cwd=repo,
    )
    assert add_proc.returncode == 0, add_proc.stdout + add_proc.stderr
    add_payload = json.loads(add_proc.stdout.strip())
    add_msg = add_payload["gates"][0]["findings"][0]["message"]
    assert note_body not in add_msg
    first_id = add_msg.split()[3]

    # Secret rejected (exit 1) without echoing the secret.
    fake_secret = "AK" + "IA" + "1234567890ABCDEF"
    secret_proc = _run(
        [
            str(vibe_bin),
            "memory",
            "add",
            "-C",
            str(repo),
            "--scope",
            "project",
            "--body",
            f"Leak {fake_secret}",
        ],
        cwd=repo,
    )
    assert secret_proc.returncode == 1
    assert fake_secret not in secret_proc.stdout + secret_proc.stderr

    # Recall returns nonce-fenced active entry; off-topic query returns empty.
    recall_ok = _run(
        [str(vibe_bin), "memory", "recall", "stdlib dataclasses", "-C", str(repo)],
        cwd=repo,
    )
    assert recall_ok.returncode == 0, recall_ok.stdout + recall_ok.stderr
    assert "<<<VIBE_MEMORY:" in recall_ok.stdout
    assert "<<<END_VIBE_MEMORY:" in recall_ok.stdout
    assert note_body in recall_ok.stdout

    recall_empty = _run(
        [str(vibe_bin), "memory", "recall", "quantum astrophysics", "-C", str(repo), "--json"],
        cwd=repo,
    )
    assert recall_empty.returncode == 0
    empty_findings = json.loads(recall_empty.stdout.strip())["gates"][0]["findings"]
    assert empty_findings[0]["rule"] == "memory-recalled"
    assert "Recalled 0 entries" in empty_findings[0]["message"]

    # Supersede updates active head; history returns full chain.
    updated_body = "Use frozen slotted dataclasses in core models"
    sup_proc = _run(
        [
            str(vibe_bin),
            "memory",
            "supersede",
            first_id,
            "-C",
            str(repo),
            "--tag",
            "core",
            "--body",
            updated_body,
            "--json",
        ],
        cwd=repo,
    )
    assert sup_proc.returncode == 0, sup_proc.stdout + sup_proc.stderr
    second_id = json.loads(sup_proc.stdout.strip())["gates"][0]["findings"][0]["message"].split()[3]

    after_sup = _run(
        [str(vibe_bin), "memory", "recall", "dataclasses core", "-C", str(repo)],
        cwd=repo,
    )
    assert after_sup.returncode == 0
    assert updated_body in after_sup.stdout
    assert note_body not in after_sup.stdout

    hist_proc = _run(
        [str(vibe_bin), "memory", "history", second_id, "-C", str(repo), "--json"],
        cwd=repo,
    )
    assert hist_proc.returncode == 0
    hist_findings = json.loads(hist_proc.stdout.strip())["gates"][0]["findings"]
    assert len(hist_findings) == 2

    # Healthy vault passes doctor; corrupt entry fails closed (exit 1).
    doc_ok = _run([str(vibe_bin), "memory", "doctor", "-C", str(repo)], cwd=repo)
    assert doc_ok.returncode == 0, doc_ok.stdout + doc_ok.stderr

    _write_lf(repo / ".vibe" / "memory" / "project" / "bad-entry.md", "not frontmatter\n")
    doc_bad = _run([str(vibe_bin), "memory", "doctor", "-C", str(repo)], cwd=repo)
    assert doc_bad.returncode == 1
    assert "INCOMPLETE:" in doc_bad.stdout


def test_v0_4_converge_audit_four_gaps_and_non_mutation_e2e(tmp_path: Path) -> None:
    vibe_bin = _vibe_executable()
    repo = tmp_path / "repo"
    repo.mkdir()
    _init_repo(repo)
    init_proc = _run([str(vibe_bin), "init"], cwd=repo)
    assert init_proc.returncode == 0, init_proc.stdout + init_proc.stderr

    _write_lf(repo / "src" / "present.py", "def legacy_call() -> int:\n    return 0\n")
    _write_lf(repo / "extra.py", "def old() -> int:\n    return 1\n")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "chore: seed")

    # Introduce an out-of-scope change relative to HEAD~1 (after commit below).
    _write_lf(repo / "extra.py", "def changed() -> int:\n    return 2\n")
    _git(repo, "add", "extra.py")
    _git(repo, "commit", "-m", "feat: out of scope edit")

    spec_path = repo / "docs" / "demo-spec.md"
    _write_lf(
        spec_path,
        "# Demo\n\n"
        "- [x] Everything claimed done\n"
        "<!-- enforced: src/missing.py::foo -->\n"
        "<!-- enforced: src/present.py::target_fn -->\n"
        "<!-- forbidden: src/present.py::legacy_call -->\n",
    )
    plan_path = repo / ".vibe" / "work" / "build" / "v0-4" / "demo" / "plan.md"
    _write_lf(
        plan_path,
        "# Plan\n\n- **Owns:** src/present.py\n",
    )
    audit_path = repo / ".vibe" / "work" / "debug" / "audit.md"
    initial_bytes = b"# Prior Notes\nKeep me intact.\n"
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    audit_path.write_bytes(initial_bytes)

    gap_proc = _run(
        [
            str(vibe_bin),
            "doctor",
            "-C",
            str(repo),
            "--converge",
            str(spec_path),
            "--plan",
            str(plan_path),
            "--base",
            "HEAD~1",
            "--append-to",
            str(audit_path),
            "--json",
        ],
        cwd=repo,
    )
    assert gap_proc.returncode == 1, gap_proc.stdout + gap_proc.stderr
    gap_payload = json.loads(gap_proc.stdout.strip())
    rules = {f["rule"] for f in gap_payload["gates"][0]["findings"]}
    assert {
        "converge-missing",
        "converge-partial",
        "converge-contradicts",
        "converge-unrequested",
    }.issubset(rules)

    after_gap_bytes = audit_path.read_bytes()
    assert after_gap_bytes.startswith(initial_bytes)
    assert b"## Convergence Audit Findings (" in after_gap_bytes

    # Refusing --append-to outside .vibe/work/ exits 2 without mutating target.
    outside = repo / "docs" / "outside.md"
    outside_proc = _run(
        [
            str(vibe_bin),
            "doctor",
            "-C",
            str(repo),
            "--converge",
            str(spec_path),
            "--append-to",
            str(outside),
        ],
        cwd=repo,
    )
    assert outside_proc.returncode == 2
    assert not outside.exists()

    # Resolve all gaps and prove converged run leaves --append-to byte-for-byte unchanged.
    _write_lf(repo / "src" / "missing.py", "def foo() -> int:\n    return 1\n")
    _write_lf(repo / "src" / "present.py", "def target_fn() -> int:\n    return 2\n")
    _write_lf(
        plan_path,
        "# Plan\n\n- **Owns:** src/present.py, src/missing.py, extra.py, docs/demo-spec.md\n",
    )
    ok_proc = _run(
        [
            str(vibe_bin),
            "doctor",
            "-C",
            str(repo),
            "--converge",
            str(spec_path),
            "--plan",
            str(plan_path),
            "--base",
            "HEAD~1",
            "--append-to",
            str(audit_path),
            "--json",
        ],
        cwd=repo,
    )
    assert ok_proc.returncode == 0, ok_proc.stdout + ok_proc.stderr
    assert audit_path.read_bytes() == after_gap_bytes
