"""Conditional worktree and protected-branch gate."""

import time
from pathlib import Path

from vibe.core import (
    ConfigError,
    Finding,
    GateResult,
    GitError,
    SafetyError,
    VibeConfig,
    ensure_within_root,
    evaluate_worktree_guard,
    inspect_work_dir,
)

_GATE_ID = "worktree-guard"
_ACTIVE_STATUSES = frozenset({"READY", "IN_PROGRESS"})


def _elapsed_ms(started: float) -> int:
    return max(0, int((time.perf_counter() - started) * 1000))


def run_worktree_guard(
    repo_root: Path,
    config: VibeConfig,
    *,
    parallel: bool = False,
) -> GateResult:
    """Enforce isolated worktree rules for parallel, large, or concurrent main-branch edits."""
    started = time.perf_counter()
    _ = config
    try:
        safe_root = ensure_within_root(repo_root, repo_root)
        reports = inspect_work_dir(safe_root)
        active_count = sum(1 for item in reports if item.status in _ACTIVE_STATUSES)
        findings = evaluate_worktree_guard(
            safe_root,
            parallel=parallel,
            active_work_items=active_count,
        )
    except (GitError, SafetyError, ConfigError) as exc:
        return GateResult(
            _GATE_ID,
            "error",
            _elapsed_ms(started),
            (
                Finding(
                    path=None,
                    line=None,
                    rule="worktree-guard-error",
                    message=exc.message,
                    fix=exc.fix,
                ),
            ),
        )

    status = "fail" if findings else "pass"
    return GateResult(_GATE_ID, status, _elapsed_ms(started), tuple(findings))
