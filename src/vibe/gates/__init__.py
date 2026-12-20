"""Deterministic language-agnostic core gates and gate runner."""

from collections.abc import Callable
from pathlib import Path
from typing import Literal

from vibe.core import ConfigError, ExitCode, Finding, GateResult, VibeConfig
from vibe.gates.doc_check import run_doc_check
from vibe.gates.safety_scan import run_safety_scan

GateStage = Literal["fast", "full"]
GateFunc = Callable[[Path, VibeConfig], GateResult]

_IMPLEMENTED_GATES: dict[str, tuple[GateStage, GateFunc]] = {
    "doc-check": ("fast", run_doc_check),
    "safety-scan": ("fast", run_safety_scan),
}
_PLANNED_GATES: dict[str, GateStage] = {
    "floor-guard": "fast",
    "config-protection": "fast",
    "custom-checks": "full",
}


def run_gates(
    repo_root: Path,
    config: VibeConfig,
    *,
    stage: GateStage = "full",
    gate_id: str | None = None,
) -> tuple[ExitCode, list[GateResult]]:
    """Run enabled core gates filtered by stage or execute a single gate by ID."""
    if gate_id is not None:
        if gate_id in _PLANNED_GATES:
            raise ConfigError(
                f"Gate '{gate_id}' is not yet implemented in this release slice.",
                fix="Run 'vibe check' without '--gate' or select an implemented gate.",
            )
        entry = _IMPLEMENTED_GATES.get(gate_id)
        if entry is None:
            known = ", ".join(sorted((*_IMPLEMENTED_GATES, *_PLANNED_GATES)))
            raise ConfigError(
                f"Unknown gate '{gate_id}'.",
                fix=f"Use a valid gate ID ({known}).",
            )
        _, gate_fn = entry
        result = gate_fn(repo_root, config)
        return _compute_exit_code([result]), [result]

    results: list[GateResult] = []
    for name in config.gates.enabled:
        entry = _IMPLEMENTED_GATES.get(name)
        if entry is not None:
            gate_stage, gate_fn = entry
            if stage == "fast" and gate_stage == "full":
                continue
            results.append(gate_fn(repo_root, config))
            continue

        planned_stage = _PLANNED_GATES.get(name)
        if planned_stage is not None:
            if stage == "fast" and planned_stage == "full":
                continue
            results.append(
                GateResult(
                    name,
                    "skip",
                    0,
                    (
                        Finding(
                            path=None,
                            line=None,
                            rule="gate-not-implemented",
                            message="Gate not yet implemented in Slice 3",
                            fix=None,
                        ),
                    ),
                )
            )
            continue

        known = ", ".join(sorted((*_IMPLEMENTED_GATES, *_PLANNED_GATES)))
        raise ConfigError(
            f"Unknown gate '{name}' in gates.enabled.",
            fix=f"Remove unknown gate names from vibe.toml (valid: {known}).",
        )

    return _compute_exit_code(results), results


def _compute_exit_code(results: list[GateResult]) -> ExitCode:
    if any(result.status == "error" for result in results):
        return ExitCode.ERROR
    if any(result.status == "fail" for result in results):
        return ExitCode.FAIL
    return ExitCode.PASS


__all__ = ["GateStage", "run_doc_check", "run_gates", "run_safety_scan"]
