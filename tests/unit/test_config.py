"""Unit tests for baa.core.config (minimal goat/config.toml version 2)."""

from pathlib import Path

import pytest

from baa.core import (
    DEFAULT_CAMP_TTL_DAYS,
    DEFAULT_COMMAND_TIMEOUT,
    DEFAULT_PROTECTED_FILES,
    CapabilitiesConfig,
    ConfigError,
    ConfigNotFoundError,
    ExitCode,
    TracksConfig,
    default_protected_for_mode,
    default_reviewer_for_mode,
    default_tracks_for_capabilities,
    load_config,
)


def _write_cfg(root: Path, text: str) -> Path:
    path = root / "goat" / "config.toml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_load_config_defaults_and_custom_values(tmp_path: Path) -> None:
    _write_cfg(tmp_path, "")
    cfg = load_config(tmp_path)
    assert cfg.version == 2
    _write_cfg(tmp_path, "[capabilities]\nspecs = true\n")
    assert load_config(tmp_path).version == 2
    _write_cfg(tmp_path, "version = 2\n")
    assert load_config(tmp_path).version == 2
    assert cfg.budgets.agents_max_lines == 80
    assert cfg.budgets.laws_max_lines == 100
    assert cfg.budgets.trail_max_lines == 120
    assert cfg.budgets.legend_max_lines == 100
    assert cfg.budgets.max_bytes == 20_000
    assert cfg.dag.enforce is True
    assert cfg.protected.files == DEFAULT_PROTECTED_FILES
    assert cfg.camp.ttl_days == DEFAULT_CAMP_TTL_DAYS
    assert cfg.commands.fast == ()
    assert cfg.commands.full == ()
    assert cfg.capabilities == CapabilitiesConfig(specs=True, briefs=False, literature=False)
    assert cfg.tracks == TracksConfig(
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
laws_max_lines = 90
trail_max_lines = 110
legend_max_lines = 95
max_bytes = 12000

[dag]
enforce = false

[protected]
files = ["goat/config.toml"]

[camp]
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
    assert custom.camp.ttl_days == 0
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
        'version = "0.8.0"\n',
        "version = 2\n[budgets\n",
        "version = 2\n[budgets]\nagents_max_lines = 0\n",
        "version = 2\n[budgets]\nagents_max_lines = true\n",
        "version = 2\n[dag]\nenforce = 'yes'\n",
        "version = 2\n[camp]\nttl_days = -1\n",
        "version = 2\n[camp]\nttl_days = false\n",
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
        'version = 2\n[tracks]\nplan_tracks = ["Build"]\n',
        'version = 2\n[tracks]\nlog_tracks = ["bad track"]\n',
        'version = 2\n[tracks]\nplan_tracks = ["a", "a"]\n',
        'version = 2\n[tracks]\nlog_tracks = ["a", "a"]\n',
        'version = 2\n[tracks]\nlab_tracks = ["a", "a"]\nplan_tracks = ["a"]\n',
        'version = 2\n[tracks]\nplan_tracks = ["shared"]\nlog_tracks = ["shared"]\n',
        'version = 2\n[tracks]\nplan_tracks = ["build"]\nlab_tracks = ["lab"]\n',
        'version = 2\n[tracks]\nrequire_owns = "yes"\n',
    ]
    for raw in bad_configs:
        _write_cfg(tmp_path, raw)
        with pytest.raises(ConfigError):
            load_config(tmp_path)


def test_load_config_capabilities_tracks_and_init_helpers(tmp_path: Path) -> None:
    assert default_reviewer_for_mode("cruise") == "agent"
    assert default_reviewer_for_mode("guided") == "both"
    assert default_protected_for_mode("cruise") == ("goat/config.toml",)
    assert default_protected_for_mode("guided") == ("goat/config.toml", "goat/LAWS.md")
    assert default_protected_for_mode("strict") == (
        "goat/config.toml",
        "goat/LAWS.md",
        "goat/TRAIL.md",
    )

    _write_cfg(
        tmp_path,
        "version = 2\n[capabilities]\nspecs = false\nbriefs = false\nliterature = false\n",
    )
    none_cfg = load_config(tmp_path)
    assert none_cfg.tracks == TracksConfig(
        plan_tracks=(),
        log_tracks=("debug",),
        lab_tracks=(),
    )

    _write_cfg(
        tmp_path,
        """
version = 2

[capabilities]
specs = false
briefs = true
literature = true

[protected]
files = ["custom.toml"]

[tracks]
plan_tracks = ["exp_1", "ship-2"]
log_tracks = ["lit"]
lab_tracks = ["exp_1"]
""".lstrip(),
    )
    custom = load_config(tmp_path)
    assert custom.protected.files == ("custom.toml",)
    assert custom.tracks == TracksConfig(
        plan_tracks=("exp_1", "ship-2"),
        log_tracks=("lit",),
        lab_tracks=("exp_1",),
    )

    _write_cfg(
        tmp_path,
        "version = 2\n[capabilities]\nspecs = false\nbriefs = true\nliterature = true\n"
        '[tracks]\nplan_tracks = ["build"]\n',
    )
    overridden = load_config(tmp_path)
    assert overridden.tracks.plan_tracks == ("build",)
    assert overridden.tracks.lab_tracks == ()
    assert overridden.tracks.log_tracks == ("survey", "debug")

    all_caps = CapabilitiesConfig(specs=True, briefs=True, literature=True)
    assert default_tracks_for_capabilities(all_caps) == TracksConfig(
        plan_tracks=("build", "lab", "deliver"),
        log_tracks=("survey", "debug"),
        lab_tracks=("lab",),
    )

    for bad_caps in (
        "version = 2\n[capabilities]\nunknown = true\n",
        'version = 2\n[capabilities]\nspecs = "yes"\n',
    ):
        _write_cfg(tmp_path, bad_caps)
        with pytest.raises(ConfigError):
            load_config(tmp_path)


def test_load_config_rejects_unknown_and_removed_legacy_keys(tmp_path: Path) -> None:
    legacy_configs = [
        'version = 2\nprofile = "prod"\n',
        'version = 2\nmode = "guided"\n',
        'version = 2\nreviewer = "both"\n',
    ]
    for raw in legacy_configs:
        _write_cfg(tmp_path, raw)
        with pytest.raises(ConfigError, match="Removed legacy key") as exc_info:
            load_config(tmp_path)
        assert exc_info.value.fix is not None
        assert "[capabilities]" in exc_info.value.fix

    unknown_configs = [
        "version = 2\nextra_root = 1\n",
        "version = 2\n[budgets]\nagents_max_line = 80\n",
        "version = 2\n[dag]\nenforced = true\n",
        'version = 2\n[protected]\nfile = ["goat/config.toml"]\n',
        'version = 2\n[git]\nprotected_branches = ["main"]\n',
        'version = 2\n[git]\ncommit_check = "loose"\n',
        'version = 2\n[tracks]\nplan_track = ["build"]\n',
        "version = 2\n[camp]\nttl_day = 7\n",
        "version = 2\n[commands]\nslow = []\n",
        'version = 2\n[commands]\nfast = [{ id = "lint", cmd = ["ruff"], cwd = "." }]\n',
    ]
    for raw in unknown_configs:
        _write_cfg(tmp_path, raw)
        with pytest.raises(ConfigError):
            load_config(tmp_path)

    _write_cfg(tmp_path, "version = 2\n[git]\n")
    assert load_config(tmp_path).git.commit_check == "ancestor"
    assert load_config(tmp_path).tracks.require_owns is False
    _write_cfg(tmp_path, 'version = 2\n[git]\ncommit_check = "tracked"\n')
    assert load_config(tmp_path).git.commit_check == "tracked"
    _write_cfg(tmp_path, "version = 2\n[tracks]\nrequire_owns = true\n")
    assert load_config(tmp_path).tracks.require_owns is True
