"""Unit tests for vibe.toml and .vibe/manifest.json parsing and drift detection."""

import json
import os
from pathlib import Path

import pytest

from vibe.core import (
    CONFIG_FILENAME,
    MANIFEST_FILENAME,
    STATE_DIR,
    ConfigError,
    ConfigNotFoundError,
    ExitCode,
    SafetyError,
    check_manifest_drift,
    load_config,
    load_manifest,
    sha256_file,
    write_manifest,
)
from vibe.core.config import OPTIONAL_CORE_GATES


def _valid_toml() -> str:
    return (
        "version = 1\n\n"
        "[repo]\n"
        "router_max_lines = 180\n"
        "router_max_bytes = 15000\n\n"
        "[paths]\n"
        'routers = ["AGENTS.md", "CLAUDE.md"]\n'
        'decisions_dir = "adr"\n'
        'specs_dir = ""\n'
        'rfcs_dir = "rfcs"\n\n'
        "[gates]\n"
        'enabled = ["doc-check", "safety-scan"]\n'
        'protected_configs = ["vibe.toml"]\n'
        'floor_patterns = ["@ts-ignore"]\n\n'
        "[commands]\n"
        'fast = [{ id = "ruff", cmd = ["ruff", "check", "."] }]\n'
        'full = [{ id = "pytest", cmd = ["pytest", "-q"] }]\n'
    )


def test_load_config_valid_and_utf8_bom(tmp_path: Path) -> None:
    config_path = tmp_path / CONFIG_FILENAME
    config_path.write_bytes(b"\xef\xbb\xbf" + _valid_toml().encode("utf-8"))

    cfg = load_config(tmp_path)
    assert cfg.version == 1
    assert cfg.repo.router_max_lines == 180
    assert cfg.repo.router_max_bytes == 15000
    assert cfg.paths.routers == ("AGENTS.md", "CLAUDE.md")
    assert cfg.paths.decisions_dir == "adr"
    assert cfg.paths.specs_dir is None
    assert cfg.paths.rfcs_dir == "rfcs"
    assert cfg.gates.enabled == ("doc-check", "safety-scan")
    assert cfg.gates.floor_patterns == ("@ts-ignore",)
    assert cfg.commands.fast[0].cmd == ("ruff", "check", ".")
    assert cfg.commands.full[0].cmd == ("pytest", "-q")
    assert cfg.source_path == CONFIG_FILENAME


def test_load_config_missing_raises_not_found(tmp_path: Path) -> None:
    with pytest.raises(ConfigNotFoundError) as exc_info:
        load_config(tmp_path)

    assert exc_info.value.exit_code == ExitCode.FAIL
    assert exc_info.value.fix == "vibe init"


@pytest.mark.parametrize(
    "raw_bytes",
    [
        b"version = [broken toml",
        b"\xff\xfe" + "version = 1\n".encode("utf-16-le"),
        b"version = 2\n",
        b"version = true\n",
        b"version = 1\n[repo]\nrouter_max_lines = 0\n",
        b"version = 1\n[repo]\nrouter_max_lines = true\n",
        b"version = 1\n[stacks.python]\nenabled = true\n",
        b'version = 1\n[paths]\ndecisions_dir = "../escape"\n',
        b'version = 1\n[paths]\nspecs_dir = "/abs/path"\n',
        b'version = 1\n[paths]\nrfcs_dir = "docs\\\\rfcs"\n',
        b'version = 1\n[paths]\nrouters = ["../AGENTS.md"]\n',
        b'version = 1\n[commands]\nfast = [{ id = "x", cmd = [] }]\n',
        b'version = 1\n[commands]\nfast = [{ id = "", cmd = ["a"] }]\n',
        (
            b'version = 1\n[commands]\n'
            b'fast = [{ id = "dup", cmd = ["a"] }]\n'
            b'full = [{ id = "dup", cmd = ["b"] }]\n'
        ),
        b'version = 1\n[commands]\nfast = [{ id = "doc-check", cmd = ["a"] }]\n',
        b'version = 1\n[gates]\nfloor_patterns = [""]\n',
    ],
)
def test_load_config_invalid_cases_raise_config_error(
    tmp_path: Path, raw_bytes: bytes
) -> None:
    (tmp_path / CONFIG_FILENAME).write_bytes(raw_bytes)
    with pytest.raises(ConfigError) as exc_info:
        load_config(tmp_path)
    assert exc_info.value.exit_code == ExitCode.ERROR


def test_manifest_load_and_drift_detection(tmp_path: Path) -> None:
    assert load_manifest(tmp_path) is None

    agents = tmp_path / "AGENTS.md"
    agents.write_text("# Agents\n", encoding="utf-8")
    rules = tmp_path / "RULES.md"
    rules.write_text("# Rules\n", encoding="utf-8")

    manifest_dir = tmp_path / STATE_DIR
    manifest_dir.mkdir()
    manifest_file = manifest_dir / MANIFEST_FILENAME
    payload = {
        "schema_version": 1,
        "files": {
            "AGENTS.md": sha256_file(agents, root=tmp_path),
            "RULES.md": sha256_file(rules, root=tmp_path),
        },
    }
    manifest_file.write_text(json.dumps(payload), encoding="utf-8")

    loaded = load_manifest(tmp_path)
    assert loaded is not None
    assert check_manifest_drift(tmp_path, loaded) == []

    agents.write_text("# Modified\n", encoding="utf-8")
    rules.unlink()
    assert check_manifest_drift(tmp_path, loaded) == [
        ("AGENTS.md", "modified"),
        ("RULES.md", "missing"),
    ]


@pytest.mark.parametrize(
    "bad_json",
    [
        "{not json",
        json.dumps({"schema_version": 2, "files": {}}),
        json.dumps({"schema_version": 1, "files": {"AGENTS.md": "not-a-sha256"}}),
        json.dumps({"schema_version": 1, "files": []}),
    ],
)
def test_load_manifest_invalid_json_or_schema_raises_config_error(
    tmp_path: Path, bad_json: str
) -> None:
    manifest_dir = tmp_path / STATE_DIR
    manifest_dir.mkdir()
    (manifest_dir / MANIFEST_FILENAME).write_text(bad_json, encoding="utf-8")

    with pytest.raises(ConfigError):
        load_manifest(tmp_path)


def test_symlinked_config_and_manifest_raise_safety_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real_is_symlink = Path.is_symlink

    def fake_config_symlink(self: Path) -> bool:
        if self.name == CONFIG_FILENAME:
            return True
        return real_is_symlink(self)

    monkeypatch.setattr(Path, "is_symlink", fake_config_symlink)
    with pytest.raises(SafetyError):
        load_config(tmp_path)

    def fake_manifest_symlink(self: Path) -> bool:
        if self.name == MANIFEST_FILENAME:
            return True
        return real_is_symlink(self)

    monkeypatch.setattr(Path, "is_symlink", fake_manifest_symlink)
    with pytest.raises(SafetyError):
        load_manifest(tmp_path)


def test_write_manifest_round_trip_and_formatting(tmp_path: Path) -> None:
    agents = tmp_path / "AGENTS.md"
    agents.write_text("# Agents\n", encoding="utf-8")
    rules = tmp_path / "RULES.md"
    rules.write_text("# Rules\n", encoding="utf-8")

    agents_hash = sha256_file(agents, root=tmp_path)
    rules_hash = sha256_file(rules, root=tmp_path)

    write_manifest(tmp_path, {"RULES.md": rules_hash.upper(), "AGENTS.md": agents_hash})

    manifest_dir = tmp_path / STATE_DIR
    manifest_file = manifest_dir / MANIFEST_FILENAME
    raw = manifest_file.read_text(encoding="utf-8")
    assert raw.endswith("\n")
    assert raw.isascii()
    assert list(manifest_dir.glob("*.tmp")) == []

    parsed = json.loads(raw)
    assert parsed["schema_version"] == 1
    assert list(parsed["files"].keys()) == ["AGENTS.md", "RULES.md"]
    assert parsed["files"]["RULES.md"] == rules_hash

    loaded = load_manifest(tmp_path)
    assert loaded is not None
    assert loaded == {"AGENTS.md": agents_hash, "RULES.md": rules_hash}
    assert check_manifest_drift(tmp_path, loaded) == []


def test_write_manifest_rejects_invalid_inputs(tmp_path: Path) -> None:
    valid_hash = "a" * 64
    for bad_files in (
        {"AGENTS.md": "not-a-sha256"},
        {"": valid_hash},
        {"   ": valid_hash},
        {".": valid_hash},
        {"dir/": valid_hash},
        {"bad\x00name": valid_hash},
        {str(tmp_path / "AGENTS.md"): valid_hash},
        {"dir\\AGENTS.md": valid_hash},
    ):
        with pytest.raises(ConfigError):
            write_manifest(tmp_path, bad_files)

    for traversal_path in ("../escape", "sub/../AGENTS.md"):
        with pytest.raises(SafetyError):
            write_manifest(tmp_path, {traversal_path: valid_hash})

    manifest_dir = tmp_path / STATE_DIR
    manifest_dir.mkdir(parents=True, exist_ok=True)
    manifest_file = manifest_dir / MANIFEST_FILENAME
    manifest_file.write_text(
        json.dumps({"schema_version": 1, "files": {"dir\\AGENTS.md": valid_hash}}),
        encoding="utf-8",
    )
    with pytest.raises(ConfigError):
        load_manifest(tmp_path)

    manifest_file.write_text(
        json.dumps({"schema_version": 1, "files": {"../escape": valid_hash}}),
        encoding="utf-8",
    )
    with pytest.raises(SafetyError):
        load_manifest(tmp_path)

    manifest_file.unlink()
    manifest_file.mkdir()
    with pytest.raises(ConfigError):
        write_manifest(tmp_path, {"AGENTS.md": valid_hash})


def test_write_manifest_symlinked_manifest_raises_safety_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real_is_symlink = Path.is_symlink

    def fake_manifest_symlink(self: Path) -> bool:
        if self.name == MANIFEST_FILENAME:
            return True
        return real_is_symlink(self)

    monkeypatch.setattr(Path, "is_symlink", fake_manifest_symlink)
    with pytest.raises(SafetyError):
        write_manifest(tmp_path, {"AGENTS.md": "a" * 64})


def test_load_config_prefers_root_and_falls_back_to_local(tmp_path: Path) -> None:
    local_dir = tmp_path / STATE_DIR
    local_dir.mkdir()
    local_cfg = local_dir / CONFIG_FILENAME
    local_cfg.write_text(
        "version = 1\n[repo]\nrouter_max_lines = 111\n",
        encoding="utf-8",
    )

    fallback = load_config(tmp_path)
    assert fallback.source_path == f"{STATE_DIR}/{CONFIG_FILENAME}"
    assert fallback.repo.router_max_lines == 111

    root_cfg = tmp_path / CONFIG_FILENAME
    root_cfg.write_text(
        "version = 1\n[repo]\nrouter_max_lines = 222\n",
        encoding="utf-8",
    )
    preferred = load_config(tmp_path)
    assert preferred.source_path == CONFIG_FILENAME
    assert preferred.repo.router_max_lines == 222


def test_load_config_local_invalid_symlink_and_hardlink(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    local_dir = tmp_path / STATE_DIR
    local_dir.mkdir()
    local_cfg = local_dir / CONFIG_FILENAME
    local_cfg.write_text("version = [broken\n", encoding="utf-8")

    with pytest.raises(ConfigError) as exc_info:
        load_config(tmp_path)
    assert exc_info.value.exit_code == ExitCode.ERROR
    assert f"{STATE_DIR}/{CONFIG_FILENAME}" in exc_info.value.message

    local_cfg.write_text("version = 1\n", encoding="utf-8")
    link_target = tmp_path / "hardlink.toml"
    os.link(local_cfg, link_target)
    with pytest.raises((ConfigError, SafetyError)) as hl_exc:
        load_config(tmp_path)
    assert hl_exc.value.exit_code == ExitCode.ERROR
    link_target.unlink()

    real_is_symlink = Path.is_symlink

    def fake_local_symlink(self: Path) -> bool:
        if self == local_cfg:
            return True
        return real_is_symlink(self)

    monkeypatch.setattr(Path, "is_symlink", fake_local_symlink)
    with pytest.raises(SafetyError):
        load_config(tmp_path)


def test_load_config_ratchets_exceptions_and_optional_core_gates(tmp_path: Path) -> None:
    assert OPTIONAL_CORE_GATES == (
        "commit-check",
        "shortcut-debt",
        "spec-freshness",
        "worktree-guard",
        "ci-security",
        "skill-lint",
    )
    toml_text = (
        "version = 1\n\n"
        "[gates]\n"
        'enabled = ["floor-guard", "commit-check", "shortcut-debt", "spec-freshness"]\n\n'
        "[[gates.ratchets]]\n"
        'id = "cov-min"\n'
        'file = "pyproject.toml"\n'
        'pattern = "fail_under = ([0-9.]+)"\n'
        'direction = "min"\n'
        'tier = "external"\n\n'
        "[[gates.ratchets]]\n"
        'id = "warn-max"\n'
        'file = "ruff.toml"\n'
        'pattern = "max-complexity = ([0-9]+)"\n'
        'direction = "max"\n\n'
        "[[gates.exceptions]]\n"
        'id = "cov-min"\n'
        'owner = "team-core"\n'
        'reason = "Temporary migration window"\n'
        'expiry = "2026-12-31"\n'
    )
    (tmp_path / CONFIG_FILENAME).write_text(toml_text, encoding="utf-8")

    cfg = load_config(tmp_path)
    assert len(cfg.gates.ratchets) == 2
    assert cfg.gates.ratchets[0].id == "cov-min"
    assert cfg.gates.ratchets[0].tier == "external"
    assert cfg.gates.ratchets[0].direction == "min"
    assert cfg.gates.ratchets[1].id == "warn-max"
    assert cfg.gates.ratchets[1].tier == "project"
    assert cfg.gates.ratchets[1].direction == "max"
    assert len(cfg.gates.exceptions) == 1
    assert cfg.gates.exceptions[0].expiry == "2026-12-31"


@pytest.mark.parametrize(
    "raw_toml",
    [
        'version = 1\n[commands]\nfast = [{ id = "commit-check", cmd = ["a"] }]\n',
        'version = 1\n[commands]\nfull = [{ id = "shortcut-debt", cmd = ["a"] }]\n',
        'version = 1\n[commands]\nfull = [{ id = "spec-freshness", cmd = ["a"] }]\n',
        'version = 1\n[gates]\nratchets = "not-a-list"\n',
        'version = 1\n[gates]\nratchets = ["not-a-table"]\n',
        (
            'version = 1\n[[gates.ratchets]]\nid = ""\nfile = "a.toml"\n'
            'pattern = "x = ([0-9]+)"\ndirection = "min"\n'
        ),
        (
            'version = 1\n[[gates.ratchets]]\nid = " pad "\nfile = "a.toml"\n'
            'pattern = "x = ([0-9]+)"\ndirection = "min"\n'
        ),
        (
            'version = 1\n[[gates.ratchets]]\nid = "dup"\nfile = "a.toml"\n'
            'pattern = "x = ([0-9]+)"\ndirection = "min"\n'
            '[[gates.ratchets]]\nid = "dup"\nfile = "b.toml"\n'
            'pattern = "y = ([0-9]+)"\ndirection = "max"\n'
        ),
        (
            'version = 1\n[[gates.ratchets]]\nid = "r1"\nfile = "../escape.toml"\n'
            'pattern = "x = ([0-9]+)"\ndirection = "min"\n'
        ),
        (
            'version = 1\n[[gates.ratchets]]\nid = "r1"\nfile = "C:rel.toml"\n'
            'pattern = "x = ([0-9]+)"\ndirection = "min"\n'
        ),
        (
            'version = 1\n[[gates.ratchets]]\nid = "r1"\nfile = "dir/"\n'
            'pattern = "x = ([0-9]+)"\ndirection = "min"\n'
        ),
        (
            'version = 1\n[[gates.ratchets]]\nid = "r1"\nfile = "a\\\\b.toml"\n'
            'pattern = "x = ([0-9]+)"\ndirection = "min"\n'
        ),
        (
            'version = 1\n[[gates.ratchets]]\nid = "r1"\nfile = "a.toml"\n'
            'pattern = "[unclosed"\ndirection = "min"\n'
        ),
        (
            'version = 1\n[[gates.ratchets]]\nid = "r1"\nfile = "a.toml"\n'
            'pattern = "x = [0-9]+"\ndirection = "min"\n'
        ),
        (
            'version = 1\n[[gates.ratchets]]\nid = "r1"\nfile = "a.toml"\n'
            'pattern = "x = (?:[0-9]+)"\ndirection = "min"\n'
        ),
        (
            'version = 1\n[[gates.ratchets]]\nid = "r1"\nfile = "a.toml"\n'
            'pattern = "([0-9]+)-([0-9]+)"\ndirection = "min"\n'
        ),
        (
            'version = 1\n[[gates.ratchets]]\nid = "r1"\nfile = "a.toml"\n'
            'pattern = "x = ([0-9]+)"\ndirection = "up"\n'
        ),
        (
            'version = 1\n[[gates.ratchets]]\nid = "r1"\nfile = "a.toml"\n'
            'pattern = "x = ([0-9]+)"\ndirection = "min"\ntier = "unknown"\n'
        ),
        'version = 1\n[gates]\nexceptions = "not-a-list"\n',
        'version = 1\n[gates]\nexceptions = ["not-a-table"]\n',
        (
            'version = 1\n[[gates.exceptions]]\nid = "e1"\nowner = ""\n'
            'reason = "why"\nexpiry = "2026-12-31"\n'
        ),
        (
            'version = 1\n[[gates.exceptions]]\nid = "e1"\nowner = "team"\n'
            'reason = " padded "\nexpiry = "2026-12-31"\n'
        ),
        (
            'version = 1\n[[gates.exceptions]]\nid = "dup"\nowner = "t"\n'
            'reason = "r"\nexpiry = "2026-12-31"\n'
            '[[gates.exceptions]]\nid = "dup"\nowner = "t"\n'
            'reason = "r"\nexpiry = "2026-12-31"\n'
        ),
        (
            'version = 1\n[[gates.exceptions]]\nid = "e1"\nowner = "t"\n'
            'reason = "r"\nexpiry = "2026-2-3"\n'
        ),
        (
            'version = 1\n[[gates.exceptions]]\nid = "e1"\nowner = "t"\n'
            'reason = "r"\nexpiry = "2026-02-30"\n'
        ),
        (
            'version = 1\n[[gates.exceptions]]\nid = "e1"\nowner = "t"\n'
            'reason = "r"\nexpiry = "2026-12-31T00:00:00"\n'
        ),
        (
            'version = 1\n[[gates.ratchets]]\nid = "r1"\nfile = " cfg.toml "\n'
            "pattern = 'x=(\\d+)'\ndirection = \"min\"\n"
        ),
        (
            'version = 1\n[[gates.ratchets]]\nid = "r1"\nfile = "cfg.toml\\n"\n'
            "pattern = 'x=(\\d+)'\ndirection = \"min\"\n"
        ),
        (
            'version = 1\n[[gates.exceptions]]\nid = "e1"\nowner = "bad\\nowner"\n'
            'reason = "r"\nexpiry = "2026-12-31"\n'
        ),
        (
            'version = 1\n[[gates.exceptions]]\nid = "e1"\nowner = "t"\n'
            'reason = "r"\nexpiry = 2026-12-31\n'
        ),
    ],
)
def test_load_config_invalid_ratchets_and_exceptions_raise_config_error(
    tmp_path: Path, raw_toml: str
) -> None:
    (tmp_path / CONFIG_FILENAME).write_text(raw_toml, encoding="utf-8")
    with pytest.raises(ConfigError) as exc_info:
        load_config(tmp_path)
    assert exc_info.value.exit_code == ExitCode.ERROR
