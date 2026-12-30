"""Tracks health check failing on STALE or ERROR items in goat/tracks/."""

import time
from pathlib import Path

from baa.core import (
    CLI_NAME,
    TRACKS_DIR_REL_PATH,
    BaaConfig,
    ConfigError,
    Finding,
    GateResult,
    GitError,
    SafetyError,
    elapsed_ms,
    ensure_within_root,
    find_ownership_overlaps,
    inspect_tracks,
)

_CHECK_ID = "tracks-health"
_RULE_ERROR = "tracks-health-error"
_RULE_STALE = "track-stale"
_RULE_TRACK_ERROR = "track-error"
_RULE_OVERLAP = "track-ownership-overlap"


def run_tracks_health(repo_root: Path, config: BaaConfig) -> GateResult:
    """Fail when any goat/tracks/ item derives STALE, ERROR, or overlapping active Owns."""
    started = time.perf_counter()
    try:
        safe_root = ensure_within_root(repo_root, repo_root)
        reports = inspect_tracks(
            safe_root,
            config.tracks,
            commit_check=config.git.commit_check,
        )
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

    for left_key, left_pat, right_key, right_pat in find_ownership_overlaps(reports):
        findings.append(
            Finding(
                path=f"{TRACKS_DIR_REL_PATH}/{left_key}",
                line=None,
                rule=_RULE_OVERLAP,
                message=(
                    "Concurrent active tracks own overlapping paths: "
                    f"{left_key} ({left_pat}) and {right_key} ({right_pat})"
                ),
                fix="Assign disjoint Owns paths or serialize with Depends-On",
            )
        )

    result_status = "fail" if findings else "pass"
    return GateResult(_CHECK_ID, result_status, elapsed_ms(started), tuple(findings))
