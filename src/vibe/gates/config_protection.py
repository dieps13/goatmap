"""Config protection gate preventing unapproved edits to protected config files."""

import fnmatch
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
    get_diff_name_status,
)
from vibe.gates.ratchets import is_protected_edit_allowed_by_ratchets

_GATE_ID = "config-protection"
_RULE_ERROR = "config-protection-error"
_RULE_CHANGED = "protected-config-changed"
_FIX_CHANGED = "Revert or pass --allow-config-change"
_BLOCKED_STATUSES = frozenset({"M", "D", "R", "T"})


def _elapsed_ms(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)


def _matches_any(path: str, patterns: tuple[str, ...]) -> bool:
    lowered = path.lower()
    return any(fnmatch.fnmatchcase(lowered, pattern.lower()) for pattern in patterns)


def run_config_protection(
    repo_root: Path,
    config: VibeConfig,
    *,
    base: str | None = None,
    allow_config_change: bool = False,
) -> GateResult:
    """Fail when protected config files are modified, deleted, renamed, or type-changed."""
    started = time.perf_counter()
    try:
        safe_root = ensure_within_root(repo_root, repo_root)
        # Always compute diff status so invalid --base or non-git dirs fail closed.
        changes = get_diff_name_status(safe_root, base=base)
    except (GitError, SafetyError, ConfigError) as exc:
        return GateResult(
            _GATE_ID,
            "error",
            _elapsed_ms(started),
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

    if allow_config_change:
        return GateResult(_GATE_ID, "pass", _elapsed_ms(started))

    patterns = tuple(pattern.replace("\\", "/") for pattern in config.gates.protected_configs)
    findings: list[Finding] = []
    seen: set[tuple[str, str]] = set()
    try:
        for status, rel_path, old_path in changes:
            if status == "A" or status not in _BLOCKED_STATUSES:
                continue
            candidates = [rel_path.replace("\\", "/")]
            if old_path is not None:
                candidates.append(old_path.replace("\\", "/"))
            for candidate in candidates:
                if not _matches_any(candidate, patterns):
                    continue
                if status == "M" and is_protected_edit_allowed_by_ratchets(
                    safe_root,
                    config,
                    candidate,
                    base=base,
                ):
                    continue
                key = (candidate, _RULE_CHANGED)
                if key in seen:
                    continue
                seen.add(key)
                findings.append(
                    Finding(
                        path=candidate,
                        line=None,
                        rule=_RULE_CHANGED,
                        message=f"Protected config modified ({status})",
                        fix=_FIX_CHANGED,
                    )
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
                    rule=_RULE_ERROR,
                    message=exc.message,
                    fix=exc.fix,
                ),
            ),
        )

    result_status = "fail" if findings else "pass"
    return GateResult(_GATE_ID, result_status, _elapsed_ms(started), tuple(findings))
