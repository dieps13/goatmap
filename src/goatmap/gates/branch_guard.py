"""Opt-in branch and tag guard blocking direct work on protected branches."""

import time
from pathlib import Path

from goatmap.core import (
    ConfigError,
    Finding,
    GateResult,
    GitError,
    GoatMapConfig,
    SafetyError,
    elapsed_ms,
    ensure_within_root,
    get_current_branch,
    get_dirty_count,
    is_git_repo,
    list_matching_tags,
)

_CHECK_ID = "branch-guard"
_RULE_ERROR = "branch-guard-error"
_RULE_PROTECTED = "protected-branch"


def run_branch_guard(
    repo_root: Path,
    config: GoatMapConfig,
    *,
    allow_main: bool = False,
) -> GateResult:
    """Fail when active branch is protected (opt-in via [git] in goat/config.toml)."""
    started = time.perf_counter()
    if not config.git.protect_branches or allow_main:
        return GateResult(_CHECK_ID, "pass", elapsed_ms(started))

    try:
        safe_root = ensure_within_root(repo_root, repo_root)
        if not is_git_repo(safe_root):
            return GateResult(_CHECK_ID, "pass", elapsed_ms(started))
        if config.git.protect_after_tag and not list_matching_tags(
            safe_root, config.git.protect_after_tag
        ):
            return GateResult(_CHECK_ID, "pass", elapsed_ms(started))
        branch = get_current_branch(safe_root)
        is_protected = branch in config.git.protect_branches
        dirty_count = get_dirty_count(safe_root) if is_protected else 0
    except (GitError, SafetyError, ConfigError) as exc:
        return GateResult(
            _CHECK_ID,
            "error",
            elapsed_ms(started),
            (
                Finding(
                    path=None,
                    line=None,
                    rule=_RULE_ERROR,
                    message=exc.message,
                    fix=exc.fix,
                ),
            ),
        )

    if is_protected and dirty_count > 0:
        return GateResult(
            _CHECK_ID,
            "fail",
            elapsed_ms(started),
            (
                Finding(
                    path=None,
                    line=None,
                    rule=_RULE_PROTECTED,
                    message=(
                        f"Uncommitted changes on protected branch '{branch}' "
                        "are blocked by [git].protect_branches"
                    ),
                    fix=(
                        "Switch to a feature branch (git switch -c feat/<slug>) "
                        "or pass --allow-main"
                    ),
                ),
            ),
        )
    return GateResult(_CHECK_ID, "pass", elapsed_ms(started))
