"""Unit tests for vibe.core.verdict_cache rebase-safe caching and fail-closed checks."""

import json
import os
import stat
import subprocess
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest

from vibe.core import verdict_cache
from vibe.core.config import (
    CommandsConfig,
    CommandSpec,
    ExceptionEntry,
    GatesConfig,
    PathsConfig,
    RatchetRule,
    RepoConfig,
    VibeConfig,
    load_config,
)
from vibe.core.models import ConfigError, Finding, GateResult, GitError, SafetyError
from vibe.core.verdict_cache import (
    VERDICT_CACHE_SCHEMA_VERSION,
    VERDICT_CACHE_SUBDIR,
    CachedVerdict,
    VerdictKey,
    compute_config_digest,
    compute_patch_id,
    compute_verdict_key,
    lookup_verdict,
    store_verdict,
)


def _git_env(tmp_home: Path) -> dict[str, str]:
    env = dict(os.environ)
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    env["HOME"] = str(tmp_home)
    env["XDG_CONFIG_HOME"] = str(tmp_home)
    env["GIT_AUTHOR_NAME"] = "Test User"
    env["GIT_AUTHOR_EMAIL"] = "test@example.com"
    env["GIT_COMMITTER_NAME"] = "Test User"
    env["GIT_COMMITTER_EMAIL"] = "test@example.com"
    return env


def _git(repo: Path, args: list[str], env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(
        ["git", *args],
        cwd=repo,
        env=env,
        shell=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert proc.returncode == 0, f"git {' '.join(args)} failed: {proc.stderr or proc.stdout}"
    return proc


def _init_repo(tmp_path: Path) -> tuple[Path, dict[str, str]]:
    home = tmp_path / "home"
    home.mkdir()
    repo = tmp_path / "repo"
    repo.mkdir()
    env = _git_env(home)
    _git(repo, ["init", "-b", "main"], env)
    _git(repo, ["config", "core.autocrlf", "false"], env)
    _git(repo, ["config", "user.name", "Test User"], env)
    _git(repo, ["config", "user.email", "test@example.com"], env)
    (repo / ".gitignore").write_text(".vibe/tmp/\n", encoding="utf-8")
    (repo / "vibe.toml").write_text("version = 1\n", encoding="utf-8")
    (repo / "tach.toml").write_text("exact = true\n", encoding="utf-8")
    (repo / "pyproject.toml").write_text('[project]\nname = "demo"\n', encoding="utf-8")
    (repo / "app.py").write_text("def value() -> int:\n    return 1\n", encoding="utf-8")
    (repo / "other.py").write_text("OTHER = 1\n", encoding="utf-8")
    _git(repo, ["add", "."], env)
    _git(repo, ["commit", "-m", "initial commit"], env)
    return repo, env


def _commit_file(repo: Path, env: dict[str, str], rel: str, content: str, message: str) -> None:
    target = repo / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    _git(repo, ["add", rel], env)
    _git(repo, ["commit", "-m", message], env)


def _passing_results() -> tuple[GateResult, ...]:
    return (
        GateResult(id="doc-check", status="pass", duration_ms=12),
        GateResult(
            id="custom-checks",
            status="skip",
            duration_ms=1,
            findings=(Finding(path=None, line=None, rule="info", message="no custom checks"),),
        ),
    )


def _cache_file(repo: Path, key: VerdictKey) -> Path:
    return repo / ".vibe" / Path(VERDICT_CACHE_SUBDIR) / f"{key.cache_key}.json"


def _store_and_load_raw(repo: Path, key: VerdictKey) -> dict[str, object]:
    path = store_verdict(repo, key, exit_code=0, results=_passing_results())
    raw: object = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(raw, dict)
    raw_dict = cast(dict[object, object], raw)
    assert all(isinstance(k, str) for k in raw_dict)
    return cast(dict[str, object], raw_dict)


def test_rebase_onto_new_base_keeps_key_and_hits_cache(tmp_path: Path) -> None:
    repo, env = _init_repo(tmp_path)
    config = load_config(repo)

    _git(repo, ["checkout", "-b", "feature"], env)
    _commit_file(repo, env, "app.py", "def value() -> int:\n    return 2\n", "feature change")

    key_before = compute_verdict_key(repo, config, stage="fast", base_ref="main")
    assert key_before is not None
    assert key_before.patch_id != "empty"

    stored_path = store_verdict(repo, key_before, exit_code=0, results=_passing_results())
    assert stored_path == _cache_file(repo, key_before)
    assert stored_path.is_file()

    _git(repo, ["checkout", "main"], env)
    _commit_file(repo, env, "other.py", "OTHER = 2\n", "unrelated main commit")
    _git(repo, ["checkout", "feature"], env)
    _git(repo, ["rebase", "main"], env)

    key_after = compute_verdict_key(repo, config, stage="fast", base_ref="main")
    assert key_after is not None
    assert key_after == key_before

    cached = lookup_verdict(repo, key_after)
    assert isinstance(cached, CachedVerdict)
    assert cached.schema_version == VERDICT_CACHE_SCHEMA_VERSION
    assert cached.cache_key == key_before.cache_key
    assert cached.exit_code == 0
    assert cached.stage == "fast"
    assert cached.base_ref == "main"
    assert len(cached.gates) == 2
    assert cached.gates[0]["id"] == "doc-check"


def test_empty_diff_uses_empty_sentinel(tmp_path: Path) -> None:
    repo, _env = _init_repo(tmp_path)
    config = load_config(repo)

    assert compute_patch_id(repo, "main") == "empty"
    key = compute_verdict_key(repo, config, stage="full", base_ref=" main ")
    assert key is not None
    assert key.patch_id == "empty"
    assert key.base_ref == "main"
    store_verdict(repo, key, exit_code=0, results=_passing_results())
    assert lookup_verdict(repo, key) is not None


def test_patch_id_distinguishes_python_indentation_and_rejects_bogus_gate_status(
    tmp_path: Path,
) -> None:
    repo, env = _init_repo(tmp_path)
    config = load_config(repo)
    _git(repo, ["checkout", "-b", "ind1"], env)
    _commit_file(repo, env, "ind.py", "if True:\n    x = 1\n", "indented")
    pid1 = compute_patch_id(repo, "main")
    assert pid1 is not None

    _git(repo, ["checkout", "main"], env)
    _git(repo, ["checkout", "-b", "ind2"], env)
    _commit_file(repo, env, "ind.py", "if True:\nx = 1\n", "unindented")
    pid2 = compute_patch_id(repo, "main")
    assert pid2 is not None
    assert pid1 != pid2

    key = compute_verdict_key(repo, config, stage="fast", base_ref="main")
    assert key is not None
    cache_path = store_verdict(repo, key, exit_code=0, results=_passing_results())
    import json

    tampered = json.loads(cache_path.read_text(encoding="utf-8"))
    tampered["gates"] = [{"id": "doc-check", "status": "bogus", "duration_ms": 0, "findings": []}]
    cache_path.write_text(json.dumps(tampered), encoding="utf-8")
    assert lookup_verdict(repo, key) is None

    tampered["gates"] = [{}]
    cache_path.write_text(json.dumps(tampered), encoding="utf-8")
    assert lookup_verdict(repo, key) is None


def test_invalidation_on_patch_files_stage_base_and_version(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo, env = _init_repo(tmp_path)
    config = load_config(repo)
    _git(repo, ["checkout", "-b", "feature"], env)
    _commit_file(repo, env, "app.py", "def value() -> int:\n    return 2\n", "feature change")

    base_key = compute_verdict_key(repo, config, stage="fast", base_ref="main")
    assert base_key is not None
    store_verdict(repo, base_key, exit_code=0, results=_passing_results())
    assert lookup_verdict(repo, base_key) is not None

    # Stage change -> miss.
    stage_key = compute_verdict_key(repo, config, stage="full", base_ref="main")
    assert stage_key is not None and stage_key.cache_key != base_key.cache_key
    assert lookup_verdict(repo, stage_key) is None

    # Base ref change -> miss.
    head_key = compute_verdict_key(repo, config, stage="fast", base_ref="HEAD")
    assert head_key is not None and head_key.cache_key != base_key.cache_key
    assert lookup_verdict(repo, head_key) is None

    # Vibe version change -> miss.
    monkeypatch.setattr(verdict_cache, "__version__", "9.9.9")
    ver_key = compute_verdict_key(repo, config, stage="fast", base_ref="main")
    assert ver_key is not None and ver_key.cache_key != base_key.cache_key
    assert lookup_verdict(repo, ver_key) is None
    monkeypatch.undo()

    # In-memory config fields change -> miss.
    changed_cfg: VibeConfig = replace(
        config,
        gates=GatesConfig(
            enabled=("doc-check",),
            protected_configs=("vibe.toml",),
            floor_patterns=("TODO",),
            ratchets=(
                RatchetRule(
                    id="r1",
                    file="app.py",
                    pattern=r"(\d+)",
                    direction="max",
                    tier="project",
                ),
            ),
            exceptions=(
                ExceptionEntry(
                    id="e1",
                    owner="owner",
                    reason="reason",
                    expiry="2027-01-01",
                ),
            ),
        ),
        commands=CommandsConfig(
            fast=(CommandSpec(id="lint", cmd=("ruff", "check", ".")),),
            full=(),
        ),
    )
    mem_cfg_key = compute_verdict_key(repo, changed_cfg, stage="fast", base_ref="main")
    assert mem_cfg_key is not None and mem_cfg_key.cache_key != base_key.cache_key
    assert lookup_verdict(repo, mem_cfg_key) is None

    # Config and check script changes -> miss.
    for rel, content, msg in (
        ("vibe.toml", "version = 1\n[repo]\nrouter_max_lines = 150\n", "edit vibe.toml"),
        ("tach.toml", "exact = false\n", "edit tach.toml"),
        ("pyproject.toml", '[project]\nname = "demo2"\n', "edit pyproject.toml"),
        (".vibe/checks/check.py", "def run() -> int:\n    return 0\n", "add check"),
        ("app.py", "def value() -> int:\n    return 3\n", "edit patch"),
    ):
        prev_keys = {base_key.cache_key}
        _commit_file(repo, env, rel, content, msg)
        updated_cfg = load_config(repo)
        new_key = compute_verdict_key(repo, updated_cfg, stage="fast", base_ref="main")
        assert new_key is not None
        assert new_key.cache_key not in prev_keys
        assert lookup_verdict(repo, new_key) is None
        base_key = new_key


def test_dirty_tree_and_unborn_head_return_none(tmp_path: Path) -> None:
    repo, env = _init_repo(tmp_path)
    config = load_config(repo)

    # Staged modification.
    (repo / "app.py").write_text("def value() -> int:\n    return 9\n", encoding="utf-8")
    _git(repo, ["add", "app.py"], env)
    assert compute_verdict_key(repo, config, stage="fast", base_ref="main") is None

    # Unstaged modification.
    _git(repo, ["reset", "HEAD", "app.py"], env)
    assert compute_verdict_key(repo, config, stage="fast", base_ref="main") is None
    _git(repo, ["checkout", "--", "app.py"], env)

    # Untracked non-ignored file.
    untracked = repo / "scratch.txt"
    untracked.write_text("temp\n", encoding="utf-8")
    assert compute_verdict_key(repo, config, stage="fast", base_ref="main") is None
    untracked.unlink()

    # Clean again.
    assert compute_verdict_key(repo, config, stage="fast", base_ref="main") is not None

    # Unborn HEAD while main ref exists.
    _git(repo, ["checkout", "--orphan", "unborn"], env)
    _git(repo, ["rm", "-rf", "."], env)
    assert compute_verdict_key(repo, config, stage="fast", base_ref="main") is None


def test_corrupt_and_tampered_cache_entries_return_none(tmp_path: Path) -> None:
    repo, _env = _init_repo(tmp_path)
    config = load_config(repo)
    key = compute_verdict_key(repo, config, stage="fast", base_ref="main")
    assert key is not None
    cache_path = _cache_file(repo, key)

    base_payload = _store_and_load_raw(repo, key)

    bad_payloads: list[dict[str, object]] = [
        {**base_payload, "exit_code": 1},
        {**base_payload, "exit_code": False},
        {**base_payload, "schema_version": True},
        {**base_payload, "schema_version": 2},
        {**base_payload, "cache_key": "0" * 64},
        {**base_payload, "stage": "full"},
        {**base_payload, "base_ref": "HEAD"},
        {**base_payload, "patch_id": "a" * 40},
        {**base_payload, "config_digest": "b" * 64},
        {**base_payload, "vibe_version": "0.0.0"},
        {**base_payload, "created_utc": ""},
        {**base_payload, "gates": "not-a-list"},
        {**base_payload, "gates": [{"id": "g1", "status": "fail"}]},
    ]
    for payload in bad_payloads:
        cache_path.write_text(json.dumps(payload), encoding="utf-8")
        assert lookup_verdict(repo, key) is None

    cache_path.write_text("{truncated", encoding="utf-8")
    assert lookup_verdict(repo, key) is None

    cache_path.write_bytes(b"\xff\xfeinvalid")
    assert lookup_verdict(repo, key) is None

    cache_path.write_text("[]", encoding="utf-8")
    assert lookup_verdict(repo, key) is None

    oversize = " " * (1024 * 1024 + 1)
    cache_path.write_text(oversize, encoding="utf-8")
    assert lookup_verdict(repo, key) is None


def test_store_verdict_refuses_non_pass_results(tmp_path: Path) -> None:
    repo, _env = _init_repo(tmp_path)
    config = load_config(repo)
    key = compute_verdict_key(repo, config, stage="fast", base_ref="main")
    assert key is not None

    for bad_exit in (1, 2, -1):
        with pytest.raises(ConfigError, match="non-passing verdict"):
            store_verdict(repo, key, exit_code=bad_exit, results=_passing_results())

    with pytest.raises(ConfigError, match="fail gate"):
        store_verdict(
            repo,
            key,
            exit_code=0,
            results=(GateResult(id="doc-check", status="fail", duration_ms=5),),
        )

    with pytest.raises(ConfigError, match="error gate"):
        store_verdict(
            repo,
            key,
            exit_code=0,
            results=(GateResult(id="doc-check", status="error", duration_ms=5),),
        )

    assert not _cache_file(repo, key).exists()


def test_hardlink_symlink_reparse_and_non_regular_cache_raise_safety_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo, _env = _init_repo(tmp_path)
    config = load_config(repo)
    key = compute_verdict_key(repo, config, stage="fast", base_ref="main")
    assert key is not None

    cache_path = store_verdict(repo, key, exit_code=0, results=_passing_results())

    # Hardlink refusal on lookup and store.
    alias = tmp_path / "hardlink.json"
    os.link(cache_path, alias)
    with pytest.raises(SafetyError, match="Hardlink refused"):
        lookup_verdict(repo, key)
    with pytest.raises(SafetyError, match="Hardlink refused"):
        store_verdict(repo, key, exit_code=0, results=_passing_results())
    alias.unlink()

    # Non-regular cache target (directory) refusal.
    cache_path.unlink()
    cache_path.mkdir()
    with pytest.raises(SafetyError, match="Non-regular"):
        lookup_verdict(repo, key)
    with pytest.raises(SafetyError, match="Non-regular"):
        store_verdict(repo, key, exit_code=0, results=_passing_results())
    cache_path.rmdir()

    # Mocked symlink refusal on cache file.
    store_verdict(repo, key, exit_code=0, results=_passing_results())
    real_is_symlink = Path.is_symlink

    def fake_is_symlink(self: Path) -> bool:
        if self.name == cache_path.name:
            return True
        return real_is_symlink(self)

    monkeypatch.setattr(Path, "is_symlink", fake_is_symlink)
    with pytest.raises(SafetyError, match="Symlink or junction refused"):
        lookup_verdict(repo, key)
    with pytest.raises(SafetyError, match="Symlink or junction refused"):
        store_verdict(repo, key, exit_code=0, results=_passing_results())
    monkeypatch.undo()

    # Mocked Windows reparse point refusal on cache file and verdicts dir.
    real_lstat = os.lstat

    def fake_lstat_file(path: str | os.PathLike[str]) -> object:
        if Path(path).name == cache_path.name:
            return SimpleNamespace(
                st_mode=stat.S_IFREG | 0o644,
                st_nlink=1,
                st_reparse_tag=0xA000000C,
            )
        return real_lstat(path)

    monkeypatch.setattr(os, "lstat", fake_lstat_file)
    with pytest.raises(SafetyError, match="Symlink or junction refused"):
        lookup_verdict(repo, key)
    monkeypatch.undo()

    def fake_lstat_dir(path: str | os.PathLike[str]) -> object:
        if Path(path).name == "verdicts":
            return SimpleNamespace(
                st_mode=stat.S_IFDIR | 0o755,
                st_nlink=1,
                st_reparse_tag=0xA0000003,
            )
        return real_lstat(path)

    monkeypatch.setattr(os, "lstat", fake_lstat_dir)
    with pytest.raises(SafetyError, match="Symlink or junction refused"):
        lookup_verdict(repo, key)


def test_config_digest_refuses_hardlink_and_non_dir_checks(tmp_path: Path) -> None:
    repo, _env = _init_repo(tmp_path)
    config = load_config(repo)

    checks_dir = repo / ".vibe" / "checks"
    checks_dir.mkdir(parents=True)
    script = checks_dir / "custom.py"
    script.write_text("x = 1\n", encoding="utf-8")
    alias = tmp_path / "script_link.py"
    os.link(script, alias)
    with pytest.raises(SafetyError, match="Hardlink refused"):
        compute_config_digest(repo, config)
    alias.unlink()
    script.unlink()
    checks_dir.rmdir()

    checks_file = repo / ".vibe" / "checks"
    checks_file.write_text("not a dir\n", encoding="utf-8")
    with pytest.raises(SafetyError, match="not a directory"):
        compute_config_digest(repo, config)


def test_forged_cache_key_raises_safety_error(tmp_path: Path) -> None:
    repo, _env = _init_repo(tmp_path)
    for bad_key in ("../" + "a" * 61, "A" * 64, "abc123", "0" * 63):
        forged = VerdictKey(
            cache_key=bad_key,
            stage="fast",
            base_ref="main",
            patch_id="empty",
            config_digest="0" * 64,
            vibe_version="0.1.0",
        )
        with pytest.raises(SafetyError, match="Invalid verdict cache key"):
            lookup_verdict(repo, forged)
        with pytest.raises(SafetyError, match="Invalid verdict cache key"):
            store_verdict(repo, forged, exit_code=0, results=_passing_results())


def test_invalid_base_ref_and_non_git_dir_raise_git_error(tmp_path: Path) -> None:
    non_git = tmp_path / "plain"
    non_git.mkdir()
    plain_cfg = VibeConfig(
        version=1,
        repo=RepoConfig(),
        paths=PathsConfig(),
        gates=GatesConfig(),
        commands=CommandsConfig(),
    )
    with pytest.raises(GitError, match="not inside a git repository"):
        compute_verdict_key(non_git, plain_cfg, stage="fast", base_ref="main")

    repo, _env = _init_repo(tmp_path)
    config = load_config(repo)
    for bad_ref in ("missing-ref", "-h", ""):
        with pytest.raises(GitError):
            compute_verdict_key(repo, config, stage="fast", base_ref=bad_ref)
        with pytest.raises(GitError):
            compute_patch_id(repo, bad_ref)
