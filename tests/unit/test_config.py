"""Unit tests for goatmap.core.config (goat/config.toml version 2)."""

from pathlib import Path

import pytest

from goatmap.core import (
    DEFAULT_COMMAND_TIMEOUT,
    DEFAULT_PROTECTED_FILES,
    DEFAULT_TMP_TTL_DAYS,
    ConfigError,
    ConfigNotFoundError,
    ExitCode,
    WorksConfig,
    default_protected_for_mode,
    default_reviewer_for_mode,
    default_works_for_profile,
    load_config,
)


def _write_cfg(root: Path, text: str) -> Path:
    path = root / "goat" / "config.toml"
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
    assert cfg.profile == "prod"
    assert cfg.mode == "guided"
    assert cfg.reviewer == "both"
    assert cfg.works == WorksConfig(
        plan_tracks=("build",),
        log_tracks=("debug",),
        lab_tracks=(),
    )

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
files = ["goat/config.toml"]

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
    assert custom.protected.files == ("goat/config.toml",)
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
        'version = 2\nprofile = "research"\n',
        'version = 2\nmode = "turbo"\n',
        'version = 2\nreviewer = "bot"\n',
        'version = 2\n[works]\nplan_tracks = ["Build"]\n',
        'version = 2\n[works]\nlog_tracks = ["bad track"]\n',
        'version = 2\n[works]\nplan_tracks = ["a", "a"]\n',
        'version = 2\n[works]\nlog_tracks = ["a", "a"]\n',
        'version = 2\n[works]\nlab_tracks = ["a", "a"]\nplan_tracks = ["a"]\n',
        'version = 2\n[works]\nplan_tracks = ["shared"]\nlog_tracks = ["shared"]\n',
        'version = 2\n[works]\nplan_tracks = ["build"]\nlab_tracks = ["lab"]\n',
    ]
    for raw in bad_configs:
        _write_cfg(tmp_path, raw)
        with pytest.raises(ConfigError):
            load_config(tmp_path)


def test_load_config_profiles_modes_reviewers_and_works(tmp_path: Path) -> None:
    _write_cfg(tmp_path, 'version = 2\nprofile = "lab"\nmode = "cruise"\n')
    lab_cruise = load_config(tmp_path)
    assert lab_cruise.profile == "lab"
    assert lab_cruise.mode == "cruise"
    assert lab_cruise.reviewer == default_reviewer_for_mode("cruise") == "agent"
    assert lab_cruise.protected.files == default_protected_for_mode("cruise")
    assert lab_cruise.works == default_works_for_profile("lab")
    assert lab_cruise.works.plan_tracks == ("lab", "deliver")
    assert lab_cruise.works.log_tracks == ("survey",)
    assert lab_cruise.works.lab_tracks == ("lab",)

    _write_cfg(tmp_path, 'version = 2\nmode = "strict"\nreviewer = "human"\n')
    strict_cfg = load_config(tmp_path)
    assert strict_cfg.mode == "strict"
    assert strict_cfg.reviewer == "human"
    assert strict_cfg.protected.files == default_protected_for_mode("strict")
    assert "goat/PROCESS.md" in strict_cfg.protected.files

    _write_cfg(
        tmp_path,
        """
version = 2
profile = "lab"
mode = "strict"
reviewer = "agent"

[protected]
files = ["custom.toml"]

[works]
plan_tracks = ["exp_1", "ship-2"]
log_tracks = ["lit"]
lab_tracks = ["exp_1"]
""".lstrip(),
    )
    custom = load_config(tmp_path)
    assert custom.protected.files == ("custom.toml",)
    assert custom.reviewer == "agent"
    assert custom.works == WorksConfig(
        plan_tracks=("exp_1", "ship-2"),
        log_tracks=("lit",),
        lab_tracks=("exp_1",),
    )

    _write_cfg(
        tmp_path,
        'version = 2\nprofile = "lab"\n[works]\nplan_tracks = ["build"]\n',
    )
    overridden = load_config(tmp_path)
    assert overridden.works.plan_tracks == ("build",)
    assert overridden.works.lab_tracks == ()
    assert overridden.works.log_tracks == ("survey",)
