"""GoatMap v2 deterministic checks: 5 core checks plus configured repo commands."""

from pathlib import Path

from goatmap.core import CORE_CHECK_IDS, ConfigError, GateResult, GoatMapConfig
from goatmap.gates.custom_checks import run_custom_checks
from goatmap.gates.external_commands import run_external_command, run_external_commands
from goatmap.gates.markdown_dag import run_markdown_dag
from goatmap.gates.protected_files import run_protected_files
from goatmap.gates.safety_scan import run_safety_scan
from goatmap.gates.tmp_guard import run_tmp_guard


def _dispatch_core_check(
    check_id: str,
    repo_root: Path,
    config: GoatMapConfig,
    *,
    allow_protected: bool,
) -> GateResult:
    if check_id == "markdown-dag":
        return run_markdown_dag(repo_root, config)
    if check_id == "tmp-guard":
        return run_tmp_guard(repo_root, config, prune=True)
    if check_id == "safety":
        return run_safety_scan(repo_root, config)
    if check_id == "protected-files":
        return run_protected_files(repo_root, config, allow_protected=allow_protected)
    if check_id == "tools-checks":
        return run_custom_checks(repo_root, config)
    raise ConfigError(
        f"Unknown check '{check_id}'.",
        fix=f"Use a valid check ID ({', '.join(CORE_CHECK_IDS)}).",
    )


def run_checks(
    repo_root: Path,
    config: GoatMapConfig,
    *,
    fast: bool = False,
    only: str | None = None,
    allow_protected: bool = False,
) -> list[GateResult]:
    """Run GoatMap v2 core checks and configured commands, or a single check/command by ID."""
    all_commands = (*config.commands.fast, *config.commands.full)
    if only is not None:
        if only in CORE_CHECK_IDS:
            return [
                _dispatch_core_check(
                    only,
                    repo_root,
                    config,
                    allow_protected=allow_protected,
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
        ("markdown-dag", "tmp-guard", "safety", "protected-files")
        if fast
        else CORE_CHECK_IDS
    )
    results = [
        _dispatch_core_check(
            check_id,
            repo_root,
            config,
            allow_protected=allow_protected,
        )
        for check_id in core_ids
    ]
    results.extend(run_external_commands(repo_root, config, fast=fast))
    return results


__all__ = [
    "run_checks",
    "run_custom_checks",
    "run_external_command",
    "run_external_commands",
    "run_markdown_dag",
    "run_protected_files",
    "run_safety_scan",
    "run_tmp_guard",
]
