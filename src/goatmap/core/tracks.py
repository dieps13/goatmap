"""Append-only goat/tracks/ inspection and derived work states."""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from goatmap.core.config import TracksConfig
from goatmap.core.fs import ensure_within_root, read_text_and_sha256, read_text_utf8
from goatmap.core.git_utils import (
    commit_exists,
    commit_is_ancestor,
    is_git_repo,
    is_shallow_repo,
)
from goatmap.core.models import TRACKS_DIR_REL_PATH, SafetyError

TrackName = str
TrackStatus = Literal[
    "READY",
    "BLOCKED",
    "IN_PROGRESS",
    "STALE",
    "OPEN",
    "INVESTIGATING",
    "DONE",
    "ERROR",
]

_FENCE_MARKER_RE = re.compile(r"^\s*(`{3,}|~{3,})")
_HEADER_RE = re.compile(
    r"^\s*(?:-\s*)?(?:\*\*)?([A-Za-z][A-Za-z0-9-]*)(?:\*\*)?:\s*(?:\*\*)?\s*(.*?)\s*$"
)
_BOLD_HEADER_RE = re.compile(
    r"^\s*(?:-\s*)?\*\*([A-Za-z][A-Za-z0-9-]*):\*\*\s*(.*?)\s*$"
)
_VALID_RESULTS = frozenset({"pass", "fail", "partial"})
_VALID_LAB_OUTCOMES = frozenset({"confirmed", "disproved", "inconclusive"})
_VALID_STEP_TYPES = frozenset(
    {
        "repro",
        "hypothesis",
        "fix",
        "verified",
        "wontfix",
        "search",
        "screen",
        "extract",
        "complete",
    }
)
_TERMINAL_STEP_TYPES = frozenset({"verified", "wontfix", "complete"})
_EMPTY_MARKERS = frozenset({"", "-", "none"})
_COMMIT_SHA_RE = re.compile(r"^[0-9a-fA-F]{7,40}$")


def _check_commit_status(
    safe_root: Path,
    commit: str,
    *,
    has_git: bool,
    check_ancestor: bool,
) -> tuple[bool, str]:
    if not has_git or _COMMIT_SHA_RE.match(commit) is None or not commit_exists(safe_root, commit):
        return (False, f"commit '{commit}' not found in git")
    if check_ancestor and not commit_is_ancestor(safe_root, commit):
        return (False, f"commit '{commit}' is not an ancestor of HEAD")
    return (True, "")


@dataclass(frozen=True, slots=True)
class TrackItemReport:
    """Derived state for a single goat/tracks/ item."""

    item_id: str
    track: TrackName
    status: TrackStatus
    depends_on: tuple[str, ...] = ()
    latest_entry: str | None = None
    detail: str = ""

    def to_dict(self) -> dict[str, object]:
        """Serialize track item report into a JSON-compatible dictionary."""
        return {
            "item_id": self.item_id,
            "track": self.track,
            "status": self.status,
            "depends_on": list(self.depends_on),
            "latest_entry": self.latest_entry,
            "detail": self.detail,
        }


def _strip_fences_and_comments(text: str) -> str:
    """Drop fenced code blocks and HTML comment blocks before scanning metadata lines."""
    lines_out: list[str] = []
    fence_char: str | None = None
    fence_len = 0
    in_comment = False

    for line in text.splitlines():
        if fence_char is not None:
            stripped = line.lstrip(" ")
            run = len(stripped) - len(stripped.lstrip(fence_char))
            if run >= fence_len and stripped[run:].strip() == "":
                fence_char = None
                fence_len = 0
            continue
        if in_comment:
            end_idx = line.find("-->")
            if end_idx == -1:
                continue
            line = line[end_idx + 3 :]
            in_comment = False
        while "<!--" in line:
            start_idx = line.find("<!--")
            end_idx = line.find("-->", start_idx + 4)
            if end_idx == -1:
                line = line[:start_idx]
                in_comment = True
                break
            line = line[:start_idx] + line[end_idx + 3 :]
        fence_match = _FENCE_MARKER_RE.match(line)
        if fence_match is not None:
            marker = fence_match.group(1)
            rest = line[fence_match.end() :]
            if marker[0] != "`" or "`" not in rest:
                fence_char = marker[0]
                fence_len = len(marker)
                continue
        lines_out.append(line)
    return "\n".join(lines_out)


def _parse_headers(text: str) -> dict[str, str]:
    """Parse first occurrence of plain or bold bullet Markdown header keys."""
    headers: dict[str, str] = {}
    cleaned = _strip_fences_and_comments(text)
    for line in cleaned.splitlines():
        if line.lstrip().startswith("#"):
            if headers:
                break
            continue
        bold_match = _BOLD_HEADER_RE.match(line)
        if bold_match is not None:
            key = bold_match.group(1).lower()
            headers.setdefault(key, bold_match.group(2).strip())
            continue
        match = _HEADER_RE.match(line)
        if match is not None:
            key = match.group(1).lower()
            headers.setdefault(key, match.group(2).strip())
    return headers


def _has_forbidden_status_line(text: str) -> bool:
    """Return True if non-fenced Markdown text declares a hand-written Status header."""
    cleaned = _strip_fences_and_comments(text)
    for line in cleaned.splitlines():
        bold_match = _BOLD_HEADER_RE.match(line)
        if bold_match is not None:
            if bold_match.group(1).lower() == "status":
                return True
            continue
        match = _HEADER_RE.match(line)
        if match is not None and match.group(1).lower() == "status":
            return True
    return False


def _parse_depends_on(raw: str) -> tuple[str, ...]:
    cleaned = raw.strip().strip("`")
    if cleaned.lower() in _EMPTY_MARKERS:
        return ()
    deps: list[str] = []
    for part in cleaned.split(","):
        token = part.strip().strip("`")
        if token and token.lower() not in _EMPTY_MARKERS and token not in deps:
            deps.append(token)
    return tuple(deps)


def _list_sorted_md_files(safe_root: Path, directory: Path) -> list[Path]:
    if not directory.exists():
        return []
    safe_dir = ensure_within_root(safe_root, directory)
    if not safe_dir.is_dir():
        raise SafetyError(
            f"Expected directory but found non-directory: {safe_dir}",
            fix="Replace this entry with a regular directory.",
        )
    files: list[Path] = []
    for entry in sorted(safe_dir.iterdir(), key=lambda path: path.name):
        checked = ensure_within_root(safe_root, entry)
        if checked.is_file() and checked.suffix.lower() == ".md":
            files.append(checked)
    return files


def _detect_build_cycles(deps_by_id: dict[str, tuple[str, ...]]) -> set[str]:
    """Return work IDs participating in any Depends-On cycle via 3-color DFS."""
    color: dict[str, int] = {item_id: 0 for item_id in deps_by_id}
    in_cycle: set[str] = set()
    stack: list[str] = []

    def dfs(node: str) -> None:
        color[node] = 1
        stack.append(node)
        for dep in deps_by_id.get(node, ()):
            if dep not in deps_by_id:
                continue
            state = color[dep]
            if state == 1:
                cycle_start = stack.index(dep)
                in_cycle.update(stack[cycle_start:])
            elif state == 0:
                dfs(dep)
        stack.pop()
        color[node] = 2

    for node in sorted(deps_by_id):
        if color[node] == 0:
            dfs(node)
    return in_cycle


def _resolve_dep_key(
    dep: str,
    owner_track: str,
    known_keys: set[str],
    ids_by_bare: dict[str, list[str]],
) -> tuple[str | None, str | None]:
    """Resolve bare or track-qualified Depends-On token; return (key, error_kind)."""
    if "/" in dep:
        return (dep, None) if dep in known_keys else (None, "unknown")
    matches = ids_by_bare.get(dep, [])
    if not matches:
        return (None, "unknown")
    if len(matches) == 1:
        return (matches[0], None)
    same_track = f"{owner_track}/{dep}"
    if same_track in known_keys:
        return (same_track, None)
    return (None, "ambiguous")


def _evaluate_plan_run(
    safe_root: Path,
    *,
    is_lab: bool,
    has_git: bool,
    check_ancestor: bool,
    plan_sha: str,
    headers: dict[str, str],
    latest_name: str,
) -> tuple[TrackStatus, str]:
    rec_sha = headers.get("plan-sha", "").strip().strip("`").lower()
    outcome = headers.get("outcome", "").strip().strip("`").lower()
    result = headers.get("result", "").strip().strip("`").lower()
    commit = headers.get("commit", "").strip().strip("`")
    actor = headers.get("actor", "").strip().strip("`") or "unknown"

    if not rec_sha or rec_sha != plan_sha:
        return (
            "STALE",
            f"Plan-SHA mismatch ({rec_sha or 'missing'} != {plan_sha})",
        )

    lab_outcome = outcome or (result if result in _VALID_LAB_OUTCOMES else "")
    if is_lab and lab_outcome:
        if lab_outcome not in _VALID_LAB_OUTCOMES:
            return (
                "ERROR",
                f"invalid Outcome '{lab_outcome}' in {latest_name}",
            )
        if lab_outcome in {"confirmed", "disproved"}:
            if commit.lower() not in _EMPTY_MARKERS:
                ok, reason = _check_commit_status(
                    safe_root, commit, has_git=has_git, check_ancestor=check_ancestor
                )
                if ok:
                    return (
                        "DONE",
                        f"plan={plan_sha}, outcome={lab_outcome}, "
                        f"commit={commit[:7]}, actor={actor}",
                    )
                return ("IN_PROGRESS", reason)
            return ("DONE", f"plan={plan_sha}, outcome={lab_outcome}, actor={actor}")
        return ("IN_PROGRESS", f"outcome={lab_outcome}, actor={actor}")

    if result not in _VALID_RESULTS:
        label = "Outcome or Result" if is_lab else "Result"
        return (
            "ERROR",
            f"invalid {label} '{result or 'missing'}' in {latest_name}",
        )
    if result == "pass" and commit.lower() not in _EMPTY_MARKERS:
        ok, reason = _check_commit_status(
            safe_root, commit, has_git=has_git, check_ancestor=check_ancestor
        )
        if ok:
            return (
                "DONE",
                f"plan={plan_sha}, commit={commit[:7]}, actor={actor}",
            )
        return ("IN_PROGRESS", reason)
    return ("IN_PROGRESS", f"result={result}, actor={actor}")


def _inspect_plan_tracks(
    safe_root: Path,
    tracks_root: Path,
    *,
    plan_tracks: tuple[str, ...],
    lab_tracks: frozenset[str],
    has_git: bool,
    check_ancestor: bool,
    log_status_by_key: dict[str, TrackStatus] | None = None,
) -> list[TrackItemReport]:
    raw_items: dict[str, tuple[str, str, TrackStatus, tuple[str, ...], str | None, str]] = {}
    ids_by_bare: dict[str, list[str]] = {}
    log_statuses = log_status_by_key if log_status_by_key is not None else {}
    for log_key in log_statuses:
        _track_name, log_item_id = log_key.split("/", 1)
        ids_by_bare.setdefault(log_item_id, []).append(log_key)

    for track in plan_tracks:
        track_dir = tracks_root / track
        if not track_dir.exists():
            continue
        safe_track = ensure_within_root(safe_root, track_dir)
        if not safe_track.is_dir():
            raise SafetyError(
                f"{TRACKS_DIR_REL_PATH}/{track} is not a directory.",
                fix=f"Replace {TRACKS_DIR_REL_PATH}/{track} with a regular directory.",
            )
        is_lab = track in lab_tracks

        for entry in sorted(safe_track.iterdir(), key=lambda path: path.name):
            item_dir = ensure_within_root(safe_root, entry)
            if not item_dir.is_dir():
                continue
            item_id = item_dir.name
            key = f"{track}/{item_id}"
            ids_by_bare.setdefault(item_id, []).append(key)
            plan_path = ensure_within_root(safe_root, item_dir / "plan.md")
            if not plan_path.exists() or not plan_path.is_file():
                raw_items[key] = (track, item_id, "ERROR", (), None, "missing plan.md")
                continue

            plan_text, full_sha = read_text_and_sha256(
                plan_path, root=safe_root, allow_bom=True, refuse_hardlink=True
            )
            if _has_forbidden_status_line(plan_text):
                raw_items[key] = (
                    track,
                    item_id,
                    "ERROR",
                    (),
                    None,
                    "Status must not be written in plan.md; it is derived",
                )
                continue

            plan_sha = full_sha[:8].lower()
            plan_headers = _parse_headers(plan_text)
            depends_on = _parse_depends_on(plan_headers.get("depends-on", ""))

            run_files = _list_sorted_md_files(safe_root, item_dir / "runs")
            if not run_files:
                raw_items[key] = (track, item_id, "READY", depends_on, None, f"plan={plan_sha}")
                continue

            latest_run = run_files[-1]
            run_text = read_text_utf8(
                latest_run, root=safe_root, allow_bom=True, refuse_hardlink=True
            )
            headers = _parse_headers(run_text)
            status, detail = _evaluate_plan_run(
                safe_root,
                is_lab=is_lab,
                has_git=has_git,
                check_ancestor=check_ancestor,
                plan_sha=plan_sha,
                headers=headers,
                latest_name=latest_run.name,
            )
            raw_items[key] = (track, item_id, status, depends_on, latest_run.name, detail)

    known_keys = set(raw_items) | set(log_statuses)
    resolved_deps_by_key: dict[str, tuple[str, ...]] = {}
    dep_errors_by_key: dict[str, tuple[list[str], list[str]]] = {}
    for key, (track, _item_id, _status, deps, _latest, _detail) in raw_items.items():
        resolved: list[str] = []
        unknown: list[str] = []
        ambiguous: list[str] = []
        for dep in deps:
            target_key, err = _resolve_dep_key(dep, track, known_keys, ids_by_bare)
            if target_key is not None:
                if target_key in raw_items:
                    resolved.append(target_key)
            elif err == "ambiguous":
                ambiguous.append(dep)
            else:
                unknown.append(dep)
        resolved_deps_by_key[key] = tuple(resolved)
        dep_errors_by_key[key] = (unknown, ambiguous)

    cycle_keys = _detect_build_cycles(resolved_deps_by_key)
    resolved_items: dict[str, tuple[str, str, TrackStatus, tuple[str, ...], str | None, str]] = {}
    for key in sorted(raw_items):
        track, item_id, status, deps, latest_entry, detail = raw_items[key]
        if key in cycle_keys:
            resolved_items[key] = (
                track,
                item_id,
                "ERROR",
                deps,
                latest_entry,
                "Depends-On cycle detected",
            )
            continue

        unknown, ambiguous = dep_errors_by_key[key]
        if unknown:
            resolved_items[key] = (
                track,
                item_id,
                "ERROR",
                deps,
                latest_entry,
                f"unknown Depends-On: {', '.join(unknown)}",
            )
            continue
        if ambiguous:
            resolved_items[key] = (
                track,
                item_id,
                "ERROR",
                deps,
                latest_entry,
                f"ambiguous Depends-On: {', '.join(ambiguous)}",
            )
            continue
        resolved_items[key] = (track, item_id, status, deps, latest_entry, detail)

    reports: list[TrackItemReport] = []
    for key in sorted(resolved_items):
        track, item_id, status, deps, latest_entry, detail = resolved_items[key]
        if status == "READY":
            unmet: list[str] = []
            for dep in deps:
                target_key, _err = _resolve_dep_key(dep, track, known_keys, ids_by_bare)
                if target_key is None:
                    continue
                target_status = (
                    resolved_items[target_key][2]
                    if target_key in resolved_items
                    else log_statuses.get(target_key)
                )
                if target_status != "DONE":
                    unmet.append(dep)
            if unmet:
                status = "BLOCKED"
                detail = f"waiting on {', '.join(unmet)}"

        reports.append(
            TrackItemReport(
                item_id=item_id,
                track=track,
                status=status,
                depends_on=deps,
                latest_entry=latest_entry,
                detail=detail,
            )
        )
    return reports


def _inspect_log_track(
    safe_root: Path,
    track_dir: Path,
    *,
    track: str,
    has_git: bool,
    check_ancestor: bool,
) -> list[TrackItemReport]:
    if not track_dir.exists():
        return []
    safe_track = ensure_within_root(safe_root, track_dir)
    if not safe_track.is_dir():
        raise SafetyError(
            f"{TRACKS_DIR_REL_PATH}/{track} is not a directory.",
            fix=f"Replace {TRACKS_DIR_REL_PATH}/{track} with a regular directory.",
        )

    reports: list[TrackItemReport] = []
    for entry in sorted(safe_track.iterdir(), key=lambda path: path.name):
        item_dir = ensure_within_root(safe_root, entry)
        if not item_dir.is_dir():
            continue
        item_id = item_dir.name
        issue_path = ensure_within_root(safe_root, item_dir / "issue.md")
        topic_path = ensure_within_root(safe_root, item_dir / "topic.md")
        docs = [p for p in (issue_path, topic_path) if p.exists() and p.is_file()]
        if not docs:
            reports.append(
                TrackItemReport(
                    item_id=item_id,
                    track=track,
                    status="ERROR",
                    detail="missing issue.md or topic.md",
                )
            )
            continue

        bad_doc: str | None = None
        for doc_path in docs:
            doc_text = read_text_utf8(
                doc_path, root=safe_root, allow_bom=True, refuse_hardlink=True
            )
            if _has_forbidden_status_line(doc_text):
                bad_doc = doc_path.name
                break
        if bad_doc is not None:
            reports.append(
                TrackItemReport(
                    item_id=item_id,
                    track=track,
                    status="ERROR",
                    detail=f"Status must not be written in {bad_doc}; it is derived",
                )
            )
            continue

        step_files = _list_sorted_md_files(safe_root, item_dir / "steps")
        if not step_files:
            reports.append(
                TrackItemReport(
                    item_id=item_id,
                    track=track,
                    status="OPEN",
                    detail="no steps yet",
                )
            )
            continue

        latest_step = step_files[-1]
        step_text = read_text_utf8(
            latest_step, root=safe_root, allow_bom=True, refuse_hardlink=True
        )
        headers = _parse_headers(step_text)
        step_type = headers.get("type", "").strip().strip("`").lower()
        commit = headers.get("commit", "").strip().strip("`")
        actor = headers.get("actor", "").strip().strip("`") or "unknown"
        latest_name = latest_step.name

        if step_type not in _VALID_STEP_TYPES:
            reports.append(
                TrackItemReport(
                    item_id=item_id,
                    track=track,
                    status="ERROR",
                    latest_entry=latest_name,
                    detail=f"invalid or missing Type '{step_type}' in {latest_name}",
                )
            )
        elif step_type in _TERMINAL_STEP_TYPES:
            if commit.lower() not in _EMPTY_MARKERS:
                ok, reason = _check_commit_status(
                    safe_root, commit, has_git=has_git, check_ancestor=check_ancestor
                )
                if ok:
                    reports.append(
                        TrackItemReport(
                            item_id=item_id,
                            track=track,
                            status="DONE",
                            latest_entry=latest_name,
                            detail=f"{step_type}, commit={commit[:7]}, actor={actor}",
                        )
                    )
                else:
                    reports.append(
                        TrackItemReport(
                            item_id=item_id,
                            track=track,
                            status="INVESTIGATING",
                            latest_entry=latest_name,
                            detail=f"{step_type} step {reason}",
                        )
                    )
            else:
                reports.append(
                    TrackItemReport(
                        item_id=item_id,
                        track=track,
                        status="DONE",
                        latest_entry=latest_name,
                        detail=f"{step_type}, actor={actor}",
                    )
                )
        else:
            reports.append(
                TrackItemReport(
                    item_id=item_id,
                    track=track,
                    status="INVESTIGATING",
                    latest_entry=latest_name,
                    detail=f"type={step_type}, actor={actor}",
                )
            )
    return reports


def inspect_tracks(
    repo_root: Path,
    tracks_config: TracksConfig | None = None,
) -> list[TrackItemReport]:
    """Inspect append-only goat/tracks/ tracks and derive current statuses."""
    cfg = tracks_config if tracks_config is not None else TracksConfig()
    safe_root = ensure_within_root(repo_root, repo_root)
    tracks_root = ensure_within_root(safe_root, safe_root / TRACKS_DIR_REL_PATH)
    if not tracks_root.exists():
        return []
    if not tracks_root.is_dir():
        raise SafetyError(
            f"{TRACKS_DIR_REL_PATH} is not a directory.",
            fix=f"Replace {TRACKS_DIR_REL_PATH} with a regular directory.",
        )

    has_git = is_git_repo(safe_root)
    check_ancestor = has_git and not is_shallow_repo(safe_root)
    log_reports: list[TrackItemReport] = []
    for track in cfg.log_tracks:
        log_reports.extend(
            _inspect_log_track(
                safe_root,
                tracks_root / track,
                track=track,
                has_git=has_git,
                check_ancestor=check_ancestor,
            )
        )
    log_status_by_key: dict[str, TrackStatus] = {
        f"{item.track}/{item.item_id}": item.status for item in log_reports
    }
    reports = _inspect_plan_tracks(
        safe_root,
        tracks_root,
        plan_tracks=cfg.plan_tracks,
        lab_tracks=frozenset(cfg.lab_tracks),
        has_git=has_git,
        check_ancestor=check_ancestor,
        log_status_by_key=log_status_by_key,
    )
    reports.extend(log_reports)
    reports.sort(key=lambda item: (item.track, item.item_id))
    return reports
