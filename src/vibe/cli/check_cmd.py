"""Gate execution orchestration for `vibe check`."""

from pathlib import Path

from vibe.core import ConfigError, ExitCode, GateResult, ensure_within_root, load_config
from vibe.gates import GateStage, run_gates


def run_check(
    repo_root: Path,
    *,
    stage: GateStage = "full",
    gate: str | None = None,
    base: str | None = None,
    allow_config_change: bool = False,
) -> tuple[ExitCode, list[GateResult]]:
    """Load configuration and run core gates for the requested stage or gate ID."""
    safe_root = ensure_within_root(repo_root, repo_root)
    if not safe_root.exists() or not safe_root.is_dir():
        raise ConfigError(
            f"Directory not found or invalid: {repo_root}",
            fix="Pass an existing repository directory with -C <dir>.",
        )

    cfg = load_config(safe_root)
    return run_gates(
        safe_root,
        cfg,
        stage=stage,
        gate_id=gate,
        base=base,
        allow_config_change=allow_config_change,
    )
