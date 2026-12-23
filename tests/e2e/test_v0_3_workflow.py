"""End-to-end v0.3 workflow tests across all six promoted RFCs."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

_SHORTCUT = "short" + "cut:"


def _vibe_executable() -> Path:
    name = "vibe.exe" if os.name == "nt" else "vibe"
    candidate = Path(sys.executable).parent / name
    assert candidate.is_file(), f"Expected installed CLI at {candidate}"
    return candidate


def _find_sh() -> Path:
    found = shutil.which("sh")
    if found is not None:
        return Path(found)
    git_bin = shutil.which("git")
    if git_bin is not None:
        candidate = Path(git_bin).resolve().parent.parent / "bin" / "sh.exe"
        if candidate.is_file():
            return candidate
    if os.name == "nt":
        git_sh = Path(r"C:\Program Files\Git\bin\sh.exe")
        if git_sh.is_file():
            return git_sh
    raise AssertionError("POSIX sh executable not found for commit-msg hook E2E test")


def _isolated_git_env(extra_path: Path | None = None) -> dict[str, str]:
    env = dict(os.environ)
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    env["GIT_CONFIG_GLOBAL"] = os.devnull
    if extra_path is not None:
        env["PATH"] = f"{extra_path}{os.pathsep}{env.get('PATH', '')}"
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


def _init_repo(repo_dir: Path, *, autocrlf: str = "false") -> None:
    _git(repo_dir, "init")
    _git(repo_dir, "config", "user.name", "Vibe Test")
    _git(repo_dir, "config", "user.email", "vibe-test@example.invalid")
    _git(repo_dir, "config", "--local", "core.autocrlf", autocrlf)


def test_v0_3_init_templates_commit_hook_and_lf_doctor_e2e(tmp_path: Path) -> None:
    vibe_bin = _vibe_executable()
    _init_repo(tmp_path, autocrlf="true")

    init_proc = _run(
        [str(vibe_bin), "init", "--with-docs", "--with-commit-hook", "--install-hooks"],
        cwd=tmp_path,
    )
    assert init_proc.returncode == 0, init_proc.stdout + init_proc.stderr
    assert (tmp_path / "docs" / "rules" / "swarm.md").is_file()
    assert (tmp_path / ".githooks" / "commit-msg").is_file()
    assert "git worktree" in (tmp_path / "AGENTS.md").read_text(encoding="utf-8")

    # autocrlf=true without .gitattributes emits non-blocking advisory skip (exit 0).
    adv_proc = _run([str(vibe_bin), "doctor", "--json"], cwd=tmp_path)
    assert adv_proc.returncode == 0, adv_proc.stdout + adv_proc.stderr
    adv_gates = {g["id"]: g for g in json.loads(adv_proc.stdout.strip())["gates"]}
    assert adv_gates["line-endings"]["status"] == "skip"
    assert adv_gates["line-endings"]["findings"][0]["rule"] == "autocrlf-lf-advisory"

    # Pinning .githooks/* and .vibe/* LF turns line-endings green.
    _write_lf(tmp_path / ".gitattributes", ".githooks/* text eol=lf\n.vibe/* text eol=lf\n")
    ok_proc = _run([str(vibe_bin), "doctor", "--json"], cwd=tmp_path)
    assert ok_proc.returncode == 0, ok_proc.stdout + ok_proc.stderr
    ok_gates = {g["id"]: g for g in json.loads(ok_proc.stdout.strip())["gates"]}
    assert ok_gates["line-endings"]["status"] == "pass"

    # Execute .githooks/commit-msg directly via POSIX sh (pass 0, fail 1).
    sh_bin = _find_sh()
    env = _isolated_git_env(vibe_bin.parent)
    good_msg = tmp_path / "GOOD_MSG"
    bad_msg = tmp_path / "BAD_MSG"
    _write_lf(good_msg, "feat(core): add workflow test\n")
    _write_lf(bad_msg, "Bad SECRET_COMMIT_BODY.\n")

    hook_good = _run(
        [str(sh_bin), ".githooks/commit-msg", str(good_msg)],
        cwd=tmp_path,
        env=env,
    )
    assert hook_good.returncode == 0, hook_good.stdout + hook_good.stderr
    hook_bad = _run(
        [str(sh_bin), ".githooks/commit-msg", str(bad_msg)],
        cwd=tmp_path,
        env=env,
    )
    assert hook_bad.returncode == 1, hook_bad.stdout + hook_bad.stderr
    assert "commit-header-format" in hook_bad.stdout
    assert "SECRET_COMMIT_BODY" not in hook_bad.stdout + hook_bad.stderr
    assert "Traceback" not in hook_bad.stdout + hook_bad.stderr

    # CRLF in .githooks/commit-msg fails vibe doctor with exit 1.
    hook_path = tmp_path / ".githooks" / "commit-msg"
    hook_path.write_bytes(hook_path.read_bytes().replace(b"\n", b"\r\n"))
    crlf_proc = _run([str(vibe_bin), "doctor", "--json"], cwd=tmp_path)
    assert crlf_proc.returncode == 1, crlf_proc.stdout + crlf_proc.stderr
    crlf_gates = {g["id"]: g for g in json.loads(crlf_proc.stdout.strip())["gates"]}
    assert crlf_gates["line-endings"]["findings"][0]["rule"] == "hook-crlf"
    assert crlf_gates["line-endings"]["findings"][0]["path"] == ".githooks/commit-msg"


def test_v0_3_commit_check_shortcut_debt_and_spec_freshness_e2e(tmp_path: Path) -> None:
    vibe_bin = _vibe_executable()
    _init_repo(tmp_path)
    _write_lf(
        tmp_path / "vibe.toml",
        'version = 1\n[gates]\nenabled = ["doc-check", "commit-check", "shortcut-debt"]\n',
    )
    _write_lf(
        tmp_path / "src" / "app.py",
        f"# {_SHORTCUT} linear scan <= 100 items, index at 500\n"
        "def compute() -> int:\n    return 42\n",
    )
    _write_lf(
        tmp_path / "docs" / "specs" / "fresh.md",
        "# Fresh\n\nLast verified: 2099-01-01\n\n"
        "## Scope\n\n<!-- enforced: src/app.py::compute -->\n\n"
        "## Acceptance Criteria\n\n- [x] ok\n",
    )
    _write_lf(
        tmp_path / "docs" / "specs" / "unverified.md",
        "# Unverified\n\n## Scope\n\n<!-- enforced: src/app.py::compute -->\n\n"
        "## Acceptance Criteria\n\n- [x] ok\n",
    )
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-m", "feat: initial seed")

    # commit-check: missing flag exits 2, good exits 0, bad exits 1 with redaction, stage skips.
    miss = _run([str(vibe_bin), "check", "--gate", "commit-check"], cwd=tmp_path)
    assert miss.returncode == 2
    assert "Traceback" not in miss.stdout + miss.stderr

    good_msg = tmp_path / "MSG_GOOD"
    bad_msg = tmp_path / "MSG_BAD"
    _write_lf(good_msg, "feat(core): direct commit check\n")
    _write_lf(bad_msg, "Bad SECRET_BODY_TOKEN.\n")

    cc_ok = _run(
        [str(vibe_bin), "check", "--gate", "commit-check", "--commit-msg-file", str(good_msg)],
        cwd=tmp_path,
    )
    assert cc_ok.returncode == 0, cc_ok.stdout + cc_ok.stderr

    cc_bad = _run(
        [
            str(vibe_bin),
            "check",
            "--gate",
            "commit-check",
            "--commit-msg-file",
            str(bad_msg),
            "--json",
        ],
        cwd=tmp_path,
    )
    assert cc_bad.returncode == 1, cc_bad.stdout + cc_bad.stderr
    assert "commit-header-format" in cc_bad.stdout
    assert "SECRET_BODY_TOKEN" not in cc_bad.stdout + cc_bad.stderr

    stage_skip = _run([str(vibe_bin), "check", "--stage", "fast", "--json"], cwd=tmp_path)
    assert stage_skip.returncode == 0, stage_skip.stdout + stage_skip.stderr
    stage_gates = {g["id"]: g for g in json.loads(stage_skip.stdout.strip())["gates"]}
    assert stage_gates["commit-check"]["status"] == "skip"

    # shortcut-debt passes valid trigger, fails + redacts missing trigger.
    sc_ok = _run([str(vibe_bin), "check", "--gate", "shortcut-debt"], cwd=tmp_path)
    assert sc_ok.returncode == 0, sc_ok.stdout + sc_ok.stderr

    _write_lf(tmp_path / "src" / "bad.py", f"# {_SHORTCUT} SECRET_DEBT_TOKEN\n")
    sc_bad = _run([str(vibe_bin), "check", "--gate", "shortcut-debt", "--json"], cwd=tmp_path)
    assert sc_bad.returncode == 1, sc_bad.stdout + sc_bad.stderr
    assert "shortcut-no-trigger" in sc_bad.stdout
    assert "SECRET_DEBT_TOKEN" not in sc_bad.stdout + sc_bad.stderr
    (tmp_path / "src" / "bad.py").unlink()

    # spec-freshness reports FRESH + UNVERIFIED (0), then all 5 states (1).
    sf_ok = _run([str(vibe_bin), "check", "--gate", "spec-freshness", "--json"], cwd=tmp_path)
    assert sf_ok.returncode == 0, sf_ok.stdout + sf_ok.stderr
    sf_ok_rules = {f["rule"] for f in json.loads(sf_ok.stdout.strip())["gates"][0]["findings"]}
    assert sf_ok_rules == {"spec-fresh", "spec-unverified"}

    _write_lf(
        tmp_path / "docs" / "specs" / "bad.md",
        "# Bad\n\nLast verified: 2000-01-01\n\n"
        "<!-- enforced: src/app.py::compute -->\n"
        "<!-- enforced: src/app.py::missing_sym -->\n"
        "<!-- enforced: ../escape.py::x -->\n",
    )
    sf_bad = _run([str(vibe_bin), "check", "--gate", "spec-freshness", "--json"], cwd=tmp_path)
    assert sf_bad.returncode == 1, sf_bad.stdout + sf_bad.stderr
    sf_bad_rules = {f["rule"] for f in json.loads(sf_bad.stdout.strip())["gates"][0]["findings"]}
    assert sf_bad_rules == {
        "spec-fresh",
        "spec-unverified",
        "spec-stale",
        "spec-orphaned",
        "spec-unknown",
    }


def test_v0_3_ratchets_and_expiring_exceptions_e2e(tmp_path: Path) -> None:
    vibe_bin = _vibe_executable()
    _init_repo(tmp_path)
    _write_lf(tmp_path / "ruff.toml", "line-length = 100\nmin_cov = 80\n")
    _write_lf(
        tmp_path / "vibe.toml",
        "version = 1\n\n"
        "[gates]\n"
        'enabled = ["floor-guard", "config-protection"]\n'
        'protected_configs = ["vibe.toml", "ruff.toml"]\n\n'
        "[[gates.ratchets]]\n"
        'id = "cov"\n'
        'file = "ruff.toml"\n'
        "pattern = 'min_cov\\s*=\\s*([0-9]+)'\n"
        'direction = "min"\n'
        'tier = "project"\n\n'
        "[[gates.exceptions]]\n"
        'id = "cov"\n'
        'owner = "dev"\n'
        'reason = "temp"\n'
        'expiry = "2099-12-31"\n',
    )
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-m", "chore: seed ratchet repo")

    # Tightening threshold passes both floor-guard and config-protection silently.
    _write_lf(tmp_path / "ruff.toml", "line-length = 100\nmin_cov = 85\n")
    tight = _run([str(vibe_bin), "check", "--stage", "fast"], cwd=tmp_path)
    assert tight.returncode == 0, tight.stdout + tight.stderr

    # Loosening backed by unexpired matching exception passes floor-guard.
    _write_lf(tmp_path / "ruff.toml", "line-length = 100\nmin_cov = 70\n")
    waived = _run([str(vibe_bin), "check", "--gate", "floor-guard"], cwd=tmp_path)
    assert waived.returncode == 0, waived.stdout + waived.stderr

    # Deleting exception from vibe.toml alone passes config-protection silently.
    _write_lf(tmp_path / "ruff.toml", "line-length = 100\nmin_cov = 80\n")
    _write_lf(
        tmp_path / "vibe.toml",
        "version = 1\n\n"
        "[gates]\n"
        'enabled = ["floor-guard", "config-protection"]\n'
        'protected_configs = ["vibe.toml", "ruff.toml"]\n\n'
        "[[gates.ratchets]]\n"
        'id = "cov"\n'
        'file = "ruff.toml"\n'
        "pattern = 'min_cov\\s*=\\s*([0-9]+)'\n"
        'direction = "min"\n'
        'tier = "project"\n',
    )
    del_exc = _run([str(vibe_bin), "check", "--gate", "config-protection"], cwd=tmp_path)
    assert del_exc.returncode == 0, del_exc.stdout + del_exc.stderr

    # Commit exception-free config, then loosen threshold -> ratchet-loosened + protected-config.
    _git(tmp_path, "add", "vibe.toml")
    _git(tmp_path, "commit", "-m", "chore: remove waiver")
    _write_lf(tmp_path / "ruff.toml", "line-length = 100\nmin_cov = 70\n")
    loose = _run([str(vibe_bin), "check", "--stage", "fast", "--json"], cwd=tmp_path)
    assert loose.returncode == 1, loose.stdout + loose.stderr
    loose_rules = {
        f["rule"]
        for g in json.loads(loose.stdout.strip())["gates"]
        for f in g["findings"]
    }
    assert "ratchet-loosened" in loose_rules
    assert "protected-config-changed" in loose_rules

    # Expired exception fails floor-guard with exception-expired (exit 1).
    _write_lf(
        tmp_path / "vibe.toml",
        "version = 1\n\n"
        "[gates]\n"
        'enabled = ["floor-guard", "config-protection"]\n'
        'protected_configs = ["vibe.toml", "ruff.toml"]\n\n'
        "[[gates.ratchets]]\n"
        'id = "cov"\n'
        'file = "ruff.toml"\n'
        "pattern = 'min_cov\\s*=\\s*([0-9]+)'\n"
        'direction = "min"\n'
        'tier = "project"\n\n'
        "[[gates.exceptions]]\n"
        'id = "cov"\n'
        'owner = "dev"\n'
        'reason = "stale"\n'
        'expiry = "2000-01-01"\n',
    )
    expired = _run([str(vibe_bin), "check", "--gate", "floor-guard", "--json"], cwd=tmp_path)
    assert expired.returncode == 1, expired.stdout + expired.stderr
    expired_rules = {
        f["rule"] for f in json.loads(expired.stdout.strip())["gates"][0]["findings"]
    }
    assert expired_rules == {"exception-expired", "ratchet-loosened"}
