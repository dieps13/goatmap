"""Tracks health check failing on STALE or ERROR items in goat/tracks/."""

import time
from pathlib import Path

from goatmap.core import (
    CLI_NAME,
    TRACKS_DIR_REL_PATH,
    ConfigError,
    Finding,
    GateResult,
    GitError,
    GoatMapConfig,
    SafetyError,
    elapsed_ms,
    ensure_within_root,
    inspect_tracks,
)

_CHECK_ID = "tracks-health"
_RULE_ERROR = "tracks-health-error"
_RULE_STALE = "track-stale"
_RULE_TRACK_ERROR = "track-error"


def run_tracks_health(repo_root: Path, config: GoatMapConfig) -> GateResult:
    """Fail when any goat/tracks/ item derives STALE or ERROR state."""
    started = time.perf_counter()
    try:
        safe_root = ensure_within_root(repo_root, repo_root)
        reports = inspect_tracks(safe_root, config.tracks)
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

    findings: list[Finding] = []
    for item in reports:
        item_path = f"{TRACKS_DIR_REL_PATH}/{item.track}/{item.item_id}"
        if item.status == "STALE":
            findings.append(
                Finding(
                    path=item_path,
                    line=None,
                    rule=_RULE_STALE,
                    message=item.detail or f"{item.track}/{item.item_id} is STALE",
                    fix=f"Update run Plan-SHA or inspect with '{CLI_NAME} status --all'",
                )
            )
        elif item.status == "ERROR":
            findings.append(
                Finding(
                    path=item_path,
                    line=None,
                    rule=_RULE_TRACK_ERROR,
                    message=item.detail or f"{item.track}/{item.item_id} has ERROR state",
                    fix=f"Fix track artifact or inspect with '{CLI_NAME} status --all'",
                )
            )

    result_status = "fail" if findings else "pass"
    return GateResult(_CHECK_ID, result_status, elapsed_ms(started), tuple(findings))
