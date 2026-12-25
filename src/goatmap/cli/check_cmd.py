"""Check execution orchestration for `gmap check`."""

import os
from pathlib import Path

from goatmap.core import ConfigError, ExitCode, GateResult, ensure_within_root, load_config
from goatmap.gates import run_checks


def run_check(
    repo_root: Path,
    *,
    fast: bool = False,
    only: str | None = None,
    allow_protected: bool = False,
) -> tuple[ExitCode, list[GateResult]]:
    """Load goat/config.toml and run the 5 core checks plus configured commands."""
    safe_root = ensure_within_root(repo_root, repo_root)
    if not safe_root.exists() or not safe_root.is_dir():
        raise ConfigError(
            f"Directory not found or invalid: {repo_root}",
            fix="Pass an existing repository directory with -C <dir>.",
        )

    config = load_config(safe_root)
    effective_allow_protected = allow_protected or os.environ.get("GOATMAP_ALLOW_PROTECTED") == "1"
    results = run_checks(
        safe_root,
        config,
        fast=fast,
        only=only,
        allow_protected=effective_allow_protected,
    )
    if any(result.status == "error" for result in results):
        return ExitCode.ERROR, results
    if any(result.status == "fail" for result in results):
        return ExitCode.FAIL, results
    return ExitCode.PASS, results
