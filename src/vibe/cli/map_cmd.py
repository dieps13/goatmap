"""Command orchestration for `vibe map`."""

from pathlib import Path

from vibe.core import (
    DEFAULT_MAP_BUDGET,
    CodebaseMapResult,
    ExitCode,
    build_codebase_map,
)


def run_map(
    repo_root: Path,
    *,
    budget_bytes: int = DEFAULT_MAP_BUDGET,
) -> tuple[ExitCode, CodebaseMapResult]:
    """Build a compact deterministic symbol map for the target git repository."""
    result = build_codebase_map(repo_root, budget_bytes=budget_bytes)
    return ExitCode.PASS, result
