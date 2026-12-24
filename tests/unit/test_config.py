"""Unit tests for vibe.core.config (vibe/config.toml version 2)."""

from pathlib import Path

import pytest

from vibe.core import (
    DEFAULT_COMMAND_TIMEOUT,
    DEFAULT_PROTECTED_FILES,
    DEFAULT_TMP_TTL_DAYS,
    ConfigError,
    ConfigNotFoundError,
    ExitCode,
    load_config,
)


def _write_cfg(root: Path, text: str) -> Path:
    path = root / "vibe" / "config.toml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_load_config_defaults_and_custom_values(tmp_path: Path) -> None:
    _write_cfg(tmp_path, "version = 2\n")
    cfg = load_config(tmp_path)
    assert cfg.version == 2
    assert cfg.budgets.agents_max_lines == 80
    assert cfg.budgets.rules_max_lines == 100
    assert cfg.budgets.process_max_lines == 120
    assert cfg.budgets.terms_max_lines == 100
    assert cfg.budgets.max_bytes == 20_000
    assert cfg.dag.enforce is True
    assert cfg.protected.files == DEFAULT_PROTECTED_FILES
    assert cfg.tmp.ttl_days == DEFAULT_TMP_TTL_DAYS
    assert cfg.commands.fast == ()
    assert cfg.commands.full == ()

    _write_cfg(
        tmp_path,
        """
version = 2

[budgets]
agents_max_lines = 60
rules_max_lines = 90
process_max_lines = 110
terms_max_lines = 95
max_bytes = 12000

[dag]
enforce = false

[protected]
files = ["vibe/config.toml"]

[tmp]
ttl_days = 0

[commands]
fast = [{ id = "lint", cmd = ["ruff", "check", "."], timeout = 45 }]
full = [{ id = "tests", cmd = ["pytest", "-q"], timeout = 600.5 }]
""".lstrip(),
    )
    custom = load_config(tmp_path)
    assert custom.budgets.agents_max_lines == 60
    assert custom.dag.enforce is False
    assert custom.protected.files == ("vibe/config.toml",)
    assert custom.tmp.ttl_days == 0
    assert custom.commands.fast[0].timeout == 45.0
    assert custom.commands.full[0].timeout == 600.5

    _write_cfg(
        tmp_path,
        'version = 2\n[commands]\nfast = [{ id = "lint", cmd = ["ruff"] }]\n',
    )
    assert load_config(tmp_path).commands.fast[0].timeout == DEFAULT_COMMAND_TIMEOUT


def test_load_config_missing_and_invalid_cases(tmp_path: Path) -> None:
    with pytest.raises(ConfigNotFoundError) as exc_info:
        load_config(tmp_path)
    assert exc_info.value.exit_code == ExitCode.FAIL

    bad_configs = [
        "version = 1\n",
        "version = true\n",
        "version = 2\n[budgets\n",
        "version = 2\n[budgets]\nagents_max_lines = 0\n",
        "version = 2\n[budgets]\nagents_max_lines = true\n",
        "version = 2\n[dag]\nenforce = 'yes'\n",
        "version = 2\n[tmp]\nttl_days = -1\n",
        "version = 2\n[tmp]\nttl_days = false\n",
        'version = 2\n[protected]\nfiles = [""]\n',
        'version = 2\n[commands]\nfast = [{ id = "markdown-dag", cmd = ["echo"] }]\n',
        (
            'version = 2\n[commands]\n'
            'fast = [{ id = "dup", cmd = ["echo"] }]\n'
            'full = [{ id = "dup", cmd = ["echo"] }]\n'
        ),
        'version = 2\n[commands]\nfast = [{ id = "x", cmd = ["echo"], timeout = 0 }]\n',
        'version = 2\n[commands]\nfast = [{ id = "x", cmd = ["echo"], timeout = -5 }]\n',
        'version = 2\n[commands]\nfast = [{ id = "x", cmd = ["echo"], timeout = true }]\n',
        'version = 2\n[commands]\nfast = [{ id = "x", cmd = ["echo"], timeout = nan }]\n',
        'version = 2\n[commands]\nfast = [{ id = "x", cmd = [] }]\n',
    ]
    for raw in bad_configs:
        _write_cfg(tmp_path, raw)
        with pytest.raises(ConfigError):
            load_config(tmp_path)
