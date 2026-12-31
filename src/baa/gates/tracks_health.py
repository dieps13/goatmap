"""Tracks health check failing on STALE, ERROR, overlap, or Owns violations."""

import fnmatch
import time
from pathlib import Path

from baa.core import (
    CAMP_DIR_REL_PATH,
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
    get_diff_name_status,
    has_head_commit,
    inspect_tracks,
    is_git_repo,
    run_git,
)

_CHECK_ID = "tracks-health"
_RULE_ERROR = "tracks-health-error"
_RULE_STALE = "track-stale"
_RULE_TRACK_ERROR = "track-error"
_RULE_OVERLAP = "track-ownership-overlap"
_RULE_MISSING_OWNS = "track-missing-owns"
_RULE_OWNS_VIOLATION = "track-owns-violation"
_MAX_UNTRACKED_FILES = 2


def _glob_variants(pattern: str) -> tuple[str, ...]:
    variants = [pattern]
    idx = 0
    while idx < len(variants):
        cur = variants[idx]
        idx += 1
        if cur.startswith("**/"):
            trimmed = cur[3:]
            if trimmed and trimmed not in variants:
                variants.append(trimmed)
        pos = cur.find("/**/")
        while pos != -1:
            collapsed = f"{cur[:pos]}/{cur[pos + 4 :]}"
            if collapsed not in variants:
                variants.append(collapsed)
            pos = cur.find("/**/", pos + 1)
    return tuple(variants)


def _owns_matches_path(pattern: str, rel_path: str) -> bool:
    pat = pattern.lower()
    target = rel_path.lower()
    if any(ch in pat for ch in "*?["):
        return any(fnmatch.fnmatchcase(target, variant) for variant in _glob_variants(pat))
    return pat == "." or target == pat or target.startswith(f"{pat}/")


def _is_ignored_change(rel: str) -> bool:
    if not rel:
        return True
    if rel == CAMP_DIR_REL_PATH or rel.startswith(f"{CAMP_DIR_REL_PATH}/"):
        return True
    name = Path(rel).name
    return name.startswith(".") and name.endswith(".tmp")


def _collect_changed_paths(safe_root: Path, *, base: str | None) -> set[str] | None:
    if not is_git_repo(safe_root) or not has_head_commit(safe_root):
        return None
    changed: set[str] = set()
    for _status, rel_path, old_path in get_diff_name_status(safe_root, base=base):
        norm = rel_path.replace("\\", "/")
        if not _is_ignored_change(norm):
            changed.add(norm)
        if old_path is not None:
            norm_old = old_path.replace("\\", "/")
            if not _is_ignored_change(norm_old):
                changed.add(norm_old)
    untracked_proc = run_git(
        safe_root,
        ["ls-files", "-z", "--others", "--exclude-standard"],
    )
    if untracked_proc.returncode != 0:
        detail = untracked_proc.stderr.strip() or f"exit code {untracked_proc.returncode}"
        raise GitError(
            f"Failed to list untracked repository files: {detail}",
            fix="Verify repository health and retry.",
        )
    for raw in untracked_proc.stdout.split("\0"):
        norm = raw.replace("\\", "/")
        if not _is_ignored_change(norm):
            changed.add(norm)
    return changed


def run_tracks_health(
    repo_root: Path,
    config: BaaConfig,
    *,
    base: str | None = None,
) -> GateResult:
    """Fail on STALE, ERROR, overlapping active Owns, or require_owns violations."""
    started = time.perf_counter()
    try:
        safe_root = ensure_within_root(repo_root, repo_root)
        reports = inspect_tracks(
            safe_root,
            config.tracks,
            commit_check=config.git.commit_check,
        )
        changed_paths = (
            _collect_changed_paths(safe_root, base=base)
            if config.tracks.require_owns
            else None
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

    if config.tracks.require_owns:
        for item in reports:
            if item.status not in {"DONE", "ERROR"} and not item.owns:
                findings.append(
                    Finding(
                        path=f"{TRACKS_DIR_REL_PATH}/{item.track}/{item.item_id}",
                        line=None,
                        rule=_RULE_MISSING_OWNS,
                        message=(
                            f"Active track {item.track}/{item.item_id} is missing "
                            "required Owns header"
                        ),
                        fix=(
                            "Add '- **Owns:** <path1>, <path2>' to plan.md, "
                            "issue.md, or topic.md"
                        ),
                    )
                )

        if changed_paths:
            tracks_prefix = f"{TRACKS_DIR_REL_PATH}/"
            work_paths = sorted(p for p in changed_paths if not p.startswith(tracks_prefix))
            if work_paths:
                touched_keys: list[str] = []
                seen_keys: set[str] = set()
                for rel in sorted(changed_paths):
                    if not rel.startswith(tracks_prefix):
                        continue
                    parts = rel.split("/")
                    if len(parts) < 4:
                        continue
                    key = f"{parts[2]}/{parts[3]}"
                    if key not in seen_keys:
                        seen_keys.add(key)
                        touched_keys.append(key)

                reports_by_key = {
                    f"{item.track}/{item.item_id}": item for item in reports
                }
                touched_reports = [
                    reports_by_key[key] for key in touched_keys if key in reports_by_key
                ]
                open_reports = [
                    item for item in reports if item.status not in {"DONE", "ERROR"}
                ]
                governing = touched_reports if touched_reports else open_reports

                if not governing:
                    if len(work_paths) > _MAX_UNTRACKED_FILES:
                        sample = ", ".join(work_paths[:4])
                        findings.append(
                            Finding(
                                path=work_paths[0],
                                line=None,
                                rule=_RULE_OWNS_VIOLATION,
                                message=(
                                    f"Changed {len(work_paths)} files without an active track "
                                    f"declaring Owns ({sample})"
                                ),
                                fix=(
                                    "Create a track under goat/tracks/ with an Owns header "
                                    "covering these files"
                                ),
                            )
                        )
                else:
                    has_prior_error = any(
                        item.status == "ERROR"
                        or (item.status not in {"DONE", "ERROR"} and not item.owns)
                        for item in governing
                    )
                    if not has_prior_error:
                        allowed_owns = tuple(pat for item in governing for pat in item.owns)
                        scope_label = ", ".join(
                            f"{item.track}/{item.item_id}" for item in governing
                        )
                        for rel in work_paths:
                            if not any(
                                _owns_matches_path(pat, rel) for pat in allowed_owns
                            ):
                                findings.append(
                                    Finding(
                                        path=rel,
                                        line=None,
                                        rule=_RULE_OWNS_VIOLATION,
                                        message=(
                                            "Changed file is outside tracks' Owns paths "
                                            f"({scope_label})"
                                        ),
                                        fix=(
                                            "Add this path to the track's Owns header "
                                            "or revert the out-of-scope edit"
                                        ),
                                    )
                                )

    result_status = "fail" if findings else "pass"
    return GateResult(_CHECK_ID, result_status, elapsed_ms(started), tuple(findings))
