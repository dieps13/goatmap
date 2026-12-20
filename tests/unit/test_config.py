"""Unit tests for vibe.toml and .vibe/manifest.json parsing and drift detection."""

import json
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
)


def _valid_toml() -> str:
    return (
        "version = 1\n\n"
        "[repo]\n"
        "router_max_lines = 180\n"
        "router_max_bytes = 15000\n\n"
        "[gates]\n"
        'enabled = ["doc-check", "safety-scan"]\n'
        'protected_configs = ["vibe.toml"]\n\n'
        "[stacks.python]\n"
        "enabled = true\n"
        'fast_commands = [{ id = "ruff", cmd = ["ruff", "check", "."] }]\n'
        'full_commands = [{ id = "pytest", cmd = ["pytest", "-q"] }]\n'
    )


def test_load_config_valid_and_utf8_bom(tmp_path: Path) -> None:
    config_path = tmp_path / CONFIG_FILENAME
    config_path.write_bytes(b"\xef\xbb\xbf" + _valid_toml().encode("utf-8"))

    cfg = load_config(tmp_path)
    assert cfg.version == 1
    assert cfg.repo.router_max_lines == 180
    assert cfg.repo.router_max_bytes == 15000
    assert cfg.gates.enabled == ("doc-check", "safety-scan")
    assert cfg.stacks["python"].enabled is True
    assert cfg.stacks["python"].fast_commands[0].cmd == ("ruff", "check", ".")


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
        b"version = 1\n[stacks.rust]\nenabled = true\n",
        b'version = 1\n[stacks.python]\nenabled = true\nfast_commands = [{ id = "x", cmd = [] }]\n',
        (
            b'version = 1\n[stacks.python]\nenabled = true\n'
            b'fast_commands = [{ id = "", cmd = ["a"] }]\n'
        ),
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
