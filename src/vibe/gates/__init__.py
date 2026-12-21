"""Deterministic language-agnostic core gates and gate runner."""

from collections.abc import Callable
from pathlib import Path
from typing import Literal

from vibe.core import ConfigError, ExitCode, GateResult, VibeConfig
from vibe.gates.config_protection import run_config_protection
from vibe.gates.custom_checks import run_custom_checks
from vibe.gates.doc_check import run_doc_check
from vibe.gates.external_commands import run_external_command, run_external_commands
from vibe.gates.floor_guard import run_floor_guard
from vibe.gates.safety_scan import run_safety_scan

GateStage = Literal["fast", "full"]
GateRunner = Callable[[Path, VibeConfig, str | None, bool], GateResult]


def _call_doc_check(
    repo_root: Path,
    config: VibeConfig,
    base: str | None,
    allow_config_change: bool,
) -> GateResult:
    _ = (base, allow_config_change)
    return run_doc_check(repo_root, config)


def _call_safety_scan(
    repo_root: Path,
    config: VibeConfig,
    base: str | None,
    allow_config_change: bool,
) -> GateResult:
    _ = (base, allow_config_change)
    return run_safety_scan(repo_root, config)


def _call_floor_guard(
    repo_root: Path,
    config: VibeConfig,
    base: str | None,
    allow_config_change: bool,
) -> GateResult:
    _ = allow_config_change
    return run_floor_guard(repo_root, config, base=base)


def _call_config_protection(
    repo_root: Path,
    config: VibeConfig,
    base: str | None,
    allow_config_change: bool,
) -> GateResult:
    return run_config_protection(
        repo_root,
        config,
        base=base,
        allow_config_change=allow_config_change,
    )


def _call_custom_checks(
    repo_root: Path,
    config: VibeConfig,
    base: str | None,
    allow_config_change: bool,
) -> GateResult:
    _ = (base, allow_config_change)
    return run_custom_checks(repo_root, config)


_GATES: dict[str, tuple[GateStage, GateRunner]] = {
    "doc-check": ("fast", _call_doc_check),
    "safety-scan": ("fast", _call_safety_scan),
    "floor-guard": ("fast", _call_floor_guard),
    "config-protection": ("fast", _call_config_protection),
    "custom-checks": ("full", _call_custom_checks),
}


def run_gates(
    repo_root: Path,
    config: VibeConfig,
    *,
    stage: GateStage = "full",
    gate_id: str | None = None,
    base: str | None = None,
    allow_config_change: bool = False,
) -> tuple[ExitCode, list[GateResult]]:
    """Run enabled core gates filtered by stage or execute a single gate/command by ID."""
    all_commands = (*config.commands.fast, *config.commands.full)
    if gate_id is not None:
        entry = _GATES.get(gate_id)
        if entry is not None:
            _, gate_fn = entry
            result = gate_fn(repo_root, config, base, allow_config_change)
            return _compute_exit_code([result]), [result]

        cmd_spec = next((spec for spec in all_commands if spec.id == gate_id), None)
        if cmd_spec is not None:
            result = run_external_command(repo_root, cmd_spec)
            return _compute_exit_code([result]), [result]

        known = ", ".join(sorted((*_GATES, *(spec.id for spec in all_commands))))
        raise ConfigError(
            f"Unknown gate '{gate_id}'.",
            fix=f"Use a valid gate or command ID ({known}).",
        )

    results: list[GateResult] = []
    for name in config.gates.enabled:
        entry = _GATES.get(name)
        if entry is None:
            known = ", ".join(sorted(_GATES))
            raise ConfigError(
                f"Unknown gate '{name}' in gates.enabled.",
                fix=f"Remove unknown gate names from vibe.toml (valid: {known}).",
            )
        gate_stage, gate_fn = entry
        if stage == "fast" and gate_stage == "full":
            continue
        results.append(gate_fn(repo_root, config, base, allow_config_change))

    results.extend(run_external_commands(repo_root, config, stage=stage))
    return _compute_exit_code(results), results


def _compute_exit_code(results: list[GateResult]) -> ExitCode:
    if any(result.status == "error" for result in results):
        return ExitCode.ERROR
    if any(result.status == "fail" for result in results):
        return ExitCode.FAIL
    return ExitCode.PASS


__all__ = [
    "GateStage",
    "run_config_protection",
    "run_custom_checks",
    "run_doc_check",
    "run_external_command",
    "run_external_commands",
    "run_floor_guard",
    "run_gates",
    "run_safety_scan",
]
