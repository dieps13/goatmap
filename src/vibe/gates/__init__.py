"""Deterministic language-agnostic core gates and gate runner."""

from collections.abc import Callable
from pathlib import Path
from typing import Literal

from vibe.core import ConfigError, ExitCode, GateResult, VibeConfig
from vibe.gates.ci_security import run_ci_security
from vibe.gates.commit_check import run_commit_check
from vibe.gates.config_protection import run_config_protection
from vibe.gates.custom_checks import run_custom_checks
from vibe.gates.doc_check import run_doc_check
from vibe.gates.external_commands import run_external_command, run_external_commands
from vibe.gates.floor_guard import run_floor_guard
from vibe.gates.safety_scan import run_safety_scan
from vibe.gates.shortcut_debt import run_shortcut_debt
from vibe.gates.skill_lint import run_skill_lint
from vibe.gates.spec_freshness import run_spec_freshness
from vibe.gates.worktree_guard import run_worktree_guard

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


def _call_shortcut_debt(
    repo_root: Path,
    config: VibeConfig,
    base: str | None,
    allow_config_change: bool,
) -> GateResult:
    _ = (base, allow_config_change)
    return run_shortcut_debt(repo_root, config)


def _call_spec_freshness(
    repo_root: Path,
    config: VibeConfig,
    base: str | None,
    allow_config_change: bool,
) -> GateResult:
    _ = (base, allow_config_change)
    return run_spec_freshness(repo_root, config)


def _call_ci_security(
    repo_root: Path,
    config: VibeConfig,
    base: str | None,
    allow_config_change: bool,
) -> GateResult:
    _ = (base, allow_config_change)
    return run_ci_security(repo_root, config)


def _call_skill_lint(
    repo_root: Path,
    config: VibeConfig,
    base: str | None,
    allow_config_change: bool,
) -> GateResult:
    _ = (base, allow_config_change)
    return run_skill_lint(repo_root, config)


_GATES: dict[str, tuple[GateStage, GateRunner]] = {
    "doc-check": ("fast", _call_doc_check),
    "safety-scan": ("fast", _call_safety_scan),
    "floor-guard": ("fast", _call_floor_guard),
    "config-protection": ("fast", _call_config_protection),
    "custom-checks": ("full", _call_custom_checks),
    "shortcut-debt": ("fast", _call_shortcut_debt),
    "spec-freshness": ("full", _call_spec_freshness),
    "ci-security": ("full", _call_ci_security),
    "skill-lint": ("full", _call_skill_lint),
}
_ALL_GATE_IDS = frozenset((*_GATES, "commit-check", "worktree-guard"))


def run_gates(
    repo_root: Path,
    config: VibeConfig,
    *,
    stage: GateStage = "full",
    gate_id: str | None = None,
    base: str | None = None,
    allow_config_change: bool = False,
    commit_msg_file: Path | None = None,
    parallel: bool = False,
) -> tuple[ExitCode, list[GateResult]]:
    """Run enabled core gates filtered by stage or execute a single gate/command by ID."""
    all_commands = (*config.commands.fast, *config.commands.full)
    if gate_id is not None:
        if commit_msg_file is not None and gate_id != "commit-check":
            raise ConfigError(
                "--commit-msg-file is valid only with commit-check.",
                fix="Pass --gate commit-check alongside --commit-msg-file.",
            )
        if parallel and gate_id != "worktree-guard":
            raise ConfigError(
                "--parallel is valid only with worktree-guard.",
                fix="Pass --gate worktree-guard alongside --parallel.",
            )
        if gate_id == "commit-check":
            result = run_commit_check(
                repo_root,
                config,
                commit_msg_file=commit_msg_file,
                required=True,
            )
            return _compute_exit_code([result]), [result]
        if gate_id == "worktree-guard":
            result = run_worktree_guard(repo_root, config, parallel=parallel)
            return _compute_exit_code([result]), [result]
        entry = _GATES.get(gate_id)
        if entry is not None:
            _, gate_fn = entry
            result = gate_fn(repo_root, config, base, allow_config_change)
            return _compute_exit_code([result]), [result]

        cmd_spec = next((spec for spec in all_commands if spec.id == gate_id), None)
        if cmd_spec is not None:
            result = run_external_command(repo_root, cmd_spec)
            return _compute_exit_code([result]), [result]

        known = ", ".join(sorted((*_ALL_GATE_IDS, *(spec.id for spec in all_commands))))
        raise ConfigError(
            f"Unknown gate '{gate_id}'.",
            fix=f"Use a valid gate or command ID ({known}).",
        )

    if commit_msg_file is not None and "commit-check" not in config.gates.enabled:
        raise ConfigError(
            "--commit-msg-file requires commit-check to be enabled or targeted via --gate.",
            fix="Pass --gate commit-check or add 'commit-check' to gates.enabled.",
        )
    if parallel and "worktree-guard" not in config.gates.enabled:
        raise ConfigError(
            "--parallel requires worktree-guard to be enabled or targeted via --gate.",
            fix="Pass --gate worktree-guard or add 'worktree-guard' to gates.enabled.",
        )

    results: list[GateResult] = []
    for name in config.gates.enabled:
        if name == "commit-check":
            results.append(
                run_commit_check(
                    repo_root,
                    config,
                    commit_msg_file=commit_msg_file,
                    required=False,
                )
            )
            continue
        if name == "worktree-guard":
            results.append(run_worktree_guard(repo_root, config, parallel=parallel))
            continue
        entry = _GATES.get(name)
        if entry is None:
            known = ", ".join(sorted(_ALL_GATE_IDS))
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
