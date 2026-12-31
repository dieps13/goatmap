"""Show Me The Goat v2 deterministic checks: 7 core checks plus configured repo commands."""

from pathlib import Path

from baa.core import CORE_CHECK_IDS, BaaConfig, ConfigError, GateResult
from baa.gates.branch_guard import run_branch_guard
from baa.gates.camp_guard import run_camp_guard
from baa.gates.external_commands import run_external_command, run_external_commands
from baa.gates.gear_checks import run_gear_checks
from baa.gates.markdown_dag import run_markdown_dag
from baa.gates.protected_files import run_protected_files
from baa.gates.safety_scan import run_safety_scan
from baa.gates.tracks_health import run_tracks_health


def _dispatch_core_check(
    check_id: str,
    repo_root: Path,
    config: BaaConfig,
    *,
    allow_protected: bool,
    allow_main: bool,
    base: str | None = None,
) -> GateResult:
    if check_id == "markdown-dag":
        return run_markdown_dag(repo_root, config)
    if check_id == "camp-guard":
        return run_camp_guard(repo_root, config, prune=True)
    if check_id == "safety":
        return run_safety_scan(repo_root, config)
    if check_id == "protected-files":
        return run_protected_files(
            repo_root,
            config,
            allow_protected=allow_protected,
            base=base,
        )
    if check_id == "tracks-health":
        return run_tracks_health(repo_root, config, base=base)
    if check_id == "branch-guard":
        return run_branch_guard(repo_root, config, allow_main=allow_main)
    if check_id == "gear-checks":
        return run_gear_checks(repo_root, config, base=base)
    raise ConfigError(
        f"Unknown check '{check_id}'.",
        fix=f"Use a valid check ID ({', '.join(CORE_CHECK_IDS)}).",
    )


def run_checks(
    repo_root: Path,
    config: BaaConfig,
    *,
    fast: bool = False,
    only: str | None = None,
    allow_protected: bool = False,
    allow_main: bool = False,
    base: str | None = None,
) -> list[GateResult]:
    """Run baa v2 core checks and configured commands, or a single check/command by ID."""
    all_commands = (*config.commands.fast, *config.commands.full)
    if only is not None:
        if only in CORE_CHECK_IDS:
            return [
                _dispatch_core_check(
                    only,
                    repo_root,
                    config,
                    allow_protected=allow_protected,
                    allow_main=allow_main,
                    base=base,
                )
            ]
        cmd_spec = next((spec for spec in all_commands if spec.id == only), None)
        if cmd_spec is not None:
            return [run_external_command(repo_root, cmd_spec)]
        known = ", ".join(sorted((*CORE_CHECK_IDS, *(spec.id for spec in all_commands))))
        raise ConfigError(
            f"Unknown check or command '{only}'.",
            fix=f"Use a valid check or command ID ({known}).",
        )

    core_ids = (
        (
            "markdown-dag",
            "camp-guard",
            "safety",
            "protected-files",
            "tracks-health",
            "branch-guard",
        )
        if fast
        else CORE_CHECK_IDS
    )
    results = [
        _dispatch_core_check(
            check_id,
            repo_root,
            config,
            allow_protected=allow_protected,
            allow_main=allow_main,
            base=base,
        )
        for check_id in core_ids
    ]
    results.extend(run_external_commands(repo_root, config, fast=fast))
    return results


__all__ = [
    "run_branch_guard",
    "run_camp_guard",
    "run_checks",
    "run_external_command",
    "run_external_commands",
    "run_gear_checks",
    "run_markdown_dag",
    "run_protected_files",
    "run_safety_scan",
    "run_tracks_health",
]
