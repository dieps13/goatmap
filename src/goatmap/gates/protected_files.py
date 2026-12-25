"""Protected files check guarding critical config and governance files."""

import fnmatch
import time
from pathlib import Path

from goatmap.core import (
    ConfigError,
    Finding,
    GateResult,
    GitError,
    GoatMapConfig,
    SafetyError,
    ensure_within_root,
    get_diff_name_status,
)

_CHECK_ID = "protected-files"
_RULE_ERROR = "protected-files-error"
_RULE_CHANGED = "protected-file-changed"
_FIX_CHANGED = "Revert or pass --allow-protected"
_BLOCKED_STATUSES = frozenset({"M", "D", "R", "T"})


def _elapsed_ms(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)


def _matches_any(path: str, patterns: tuple[str, ...]) -> bool:
    lowered = path.lower()
    return any(fnmatch.fnmatchcase(lowered, pattern.lower()) for pattern in patterns)


def run_protected_files(
    repo_root: Path,
    config: GoatMapConfig,
    *,
    allow_protected: bool = False,
) -> GateResult:
    """Fail when protected files are modified, deleted, renamed, or type-changed."""
    started = time.perf_counter()
    try:
        safe_root = ensure_within_root(repo_root, repo_root)
        # Always compute diff status so non-git dirs or git errors fail closed.
        changes = get_diff_name_status(safe_root)
    except (GitError, SafetyError, ConfigError) as exc:
        return GateResult(
            _CHECK_ID,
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

    if allow_protected:
        return GateResult(_CHECK_ID, "pass", _elapsed_ms(started))

    patterns = tuple(pattern.replace("\\", "/") for pattern in config.protected.files)
    findings: list[Finding] = []
    seen: set[str] = set()
    for status, rel_path, old_path in changes:
        if status == "A" or status not in _BLOCKED_STATUSES:
            continue
        candidates = [rel_path.replace("\\", "/")]
        if old_path is not None:
            candidates.append(old_path.replace("\\", "/"))
        for candidate in candidates:
            if not _matches_any(candidate, patterns) or candidate in seen:
                continue
            seen.add(candidate)
            findings.append(
                Finding(
                    path=candidate,
                    line=None,
                    rule=_RULE_CHANGED,
                    message=f"Protected file modified ({status})",
                    fix=_FIX_CHANGED,
                )
            )

    result_status = "fail" if findings else "pass"
    return GateResult(_CHECK_ID, result_status, _elapsed_ms(started), tuple(findings))
