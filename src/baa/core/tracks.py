"""Append-only goat/tracks/ inspection and derived work states."""

import fnmatch
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Literal

from baa.core.config import CommitCheckPolicy, TracksConfig
from baa.core.fs import ensure_within_root, read_text_and_sha256, read_text_utf8
from baa.core.git_utils import (
    commit_exists,
    commit_is_ancestor,
    is_git_repo,
    is_path_tracked_clean,
    is_shallow_repo,
)
from baa.core.models import TRACKS_DIR_REL_PATH, SafetyError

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
    r"^\s*(?:-\s*)?(?:\*\*)?([A-Za-z][A-Za-z0-9-]*)(?:\*\*)?:\s*(.*?)\s*$"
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
    is_shallow: bool,
    commit_check: CommitCheckPolicy,
    receipt_rel_path: str,
) -> tuple[bool, str]:
    if not has_git or _COMMIT_SHA_RE.match(commit) is None:
        return (False, f"commit '{commit}' not found in git")
    if commit_check == "tracked":
        if (
            not is_shallow
            and commit_exists(safe_root, commit)
            and commit_is_ancestor(safe_root, commit)
        ) or is_path_tracked_clean(safe_root, receipt_rel_path):
            return (True, "")
        return (
            False,
            f"commit '{commit}' not found or receipt not committed cleanly in HEAD",
        )
    if is_shallow:
        if commit_exists(safe_root, commit) or is_path_tracked_clean(
            safe_root, receipt_rel_path
        ):
            return (True, "")
        return (False, f"commit '{commit}' not found in git")
    if not commit_exists(safe_root, commit):
        return (False, f"commit '{commit}' not found in git")
    if not commit_is_ancestor(safe_root, commit):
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
    owns: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        """Serialize track item report into a JSON-compatible dictionary."""
        return {
            "item_id": self.item_id,
            "track": self.track,
            "status": self.status,
            "depends_on": list(self.depends_on),
            "latest_entry": self.latest_entry,
            "detail": self.detail,
            "owns": list(self.owns),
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


def _parse_owns(raw: str) -> tuple[tuple[str, ...], str | None]:
    cleaned = raw.strip().strip("`")
    if cleaned.lower() in _EMPTY_MARKERS:
        return ((), None)
    owns: list[str] = []
    for part in cleaned.split(","):
        token = part.strip().strip("`")
        if token.lower() in _EMPTY_MARKERS:
            continue
        norm = token.replace("\\", "/")
        is_drive = len(norm) >= 2 and norm[0].isalpha() and norm[1] == ":"
        if (
            norm.startswith("/")
            or is_drive
            or any(ord(ch) < 32 or ord(ch) == 127 for ch in norm)
        ):
            return ((), f"invalid Owns path '{token}': must be repo-relative")
        while norm.startswith("./"):
            norm = norm[2:]
        norm = norm.rstrip("/")
        if not norm:
            norm = "."
        if ".." in PurePosixPath(norm).parts:
            return ((), f"invalid Owns path '{token}': '..' is not allowed")
        while norm.endswith("/**") or norm.endswith("/*"):
            norm = norm.rsplit("/", 1)[0]
        if norm in {"*", "**"}:
            norm = "."
        if norm not in owns:
            owns.append(norm)
    return (tuple(owns), None)


def _has_glob(pattern: str) -> bool:
    return any(ch in pattern for ch in "*?[")


def _static_glob_prefix(pattern: str) -> str:
    static: list[str] = []
    for part in pattern.split("/"):
        if _has_glob(part):
            break
        static.append(part)
    return "/".join(static) if static else "."


def _paths_overlap(left: str, right: str) -> bool:
    return (
        left == "."
        or right == "."
        or left == right
        or left.startswith(f"{right}/")
        or right.startswith(f"{left}/")
    )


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


def _owns_patterns_overlap(left: str, right: str) -> bool:
    a = left.lower()
    b = right.lower()
    a_glob = _has_glob(a)
    b_glob = _has_glob(b)
    if not a_glob and not b_glob:
        return _paths_overlap(a, b)
    a_variants = _glob_variants(a) if a_glob else (a,)
    b_variants = _glob_variants(b) if b_glob else (b,)
    if any(
        fnmatch.fnmatchcase(av, bv) or fnmatch.fnmatchcase(bv, av)
        for av in a_variants
        for bv in b_variants
    ):
        return True
    a_base = _static_glob_prefix(a) if a_glob else a
    b_base = _static_glob_prefix(b) if b_glob else b
    if a_glob and b_glob:
        return _paths_overlap(a_base, b_base)
    return _paths_overlap(a_base, b) if a_glob else _paths_overlap(a, b_base)


def find_ownership_overlaps(
    reports: Sequence[TrackItemReport],
) -> list[tuple[str, str, str, str]]:
    """Return overlapping Owns pairs across concurrent active non-serialized tracks."""
    known_keys = {f"{item.track}/{item.item_id}" for item in reports}
    ids_by_bare: dict[str, list[str]] = {}
    for item in reports:
        ids_by_bare.setdefault(item.item_id, []).append(f"{item.track}/{item.item_id}")

    deps_by_key: dict[str, tuple[str, ...]] = {}
    for item in reports:
        key = f"{item.track}/{item.item_id}"
        resolved: list[str] = []
        for dep in item.depends_on:
            target_key, _err = _resolve_dep_key(dep, item.track, known_keys, ids_by_bare)
            if target_key is not None and target_key != key:
                resolved.append(target_key)
        deps_by_key[key] = tuple(resolved)

    def transitive_deps(start: str) -> set[str]:
        seen: set[str] = set()
        stack = list(deps_by_key.get(start, ()))
        while stack:
            cur = stack.pop()
            if cur in seen:
                continue
            seen.add(cur)
            stack.extend(deps_by_key.get(cur, ()))
        return seen

    closures = {key: transitive_deps(key) for key in known_keys}
    active = sorted(
        (item for item in reports if item.status not in {"DONE", "ERROR"} and item.owns),
        key=lambda item: (item.track, item.item_id),
    )

    overlaps: list[tuple[str, str, str, str]] = []
    for idx, left in enumerate(active):
        left_key = f"{left.track}/{left.item_id}"
        for right in active[idx + 1 :]:
            right_key = f"{right.track}/{right.item_id}"
            if right_key in closures[left_key] or left_key in closures[right_key]:
                continue
            found: tuple[str, str] | None = None
            for p_left in left.owns:
                for p_right in right.owns:
                    if _owns_patterns_overlap(p_left, p_right):
                        found = (p_left, p_right)
                        break
                if found is not None:
                    break
            if found is not None:
                overlaps.append((left_key, found[0], right_key, found[1]))
    return overlaps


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
    is_shallow: bool,
    commit_check: CommitCheckPolicy,
    receipt_rel_path: str,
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
                    safe_root,
                    commit,
                    has_git=has_git,
                    is_shallow=is_shallow,
                    commit_check=commit_check,
                    receipt_rel_path=receipt_rel_path,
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
            safe_root,
            commit,
            has_git=has_git,
            is_shallow=is_shallow,
            commit_check=commit_check,
            receipt_rel_path=receipt_rel_path,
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
    is_shallow: bool,
    commit_check: CommitCheckPolicy,
    log_status_by_key: dict[str, TrackStatus] | None = None,
) -> list[TrackItemReport]:
    raw_items: dict[
        str, tuple[str, str, TrackStatus, tuple[str, ...], str | None, str, tuple[str, ...]]
    ] = {}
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

        item_dirs: list[Path] = []
        by_lower: dict[str, list[str]] = {}
        for entry in sorted(safe_track.iterdir(), key=lambda path: path.name):
            item_dir = ensure_within_root(safe_root, entry)
            if not item_dir.is_dir():
                continue
            item_dirs.append(item_dir)
            by_lower.setdefault(item_dir.name.lower(), []).append(item_dir.name)
        colliding = {
            name: sorted(names)
            for names in by_lower.values()
            if len(names) > 1
            for name in names
        }

        for item_dir in item_dirs:
            item_id = item_dir.name
            key = f"{track}/{item_id}"
            ids_by_bare.setdefault(item_id, []).append(key)
            if item_id in colliding:
                raw_items[key] = (
                    track,
                    item_id,
                    "ERROR",
                    (),
                    None,
                    f"Case-colliding track item IDs: {', '.join(colliding[item_id])} "
                    "(unsafe on Windows/macOS)",
                    (),
                )
                continue
            plan_path = ensure_within_root(safe_root, item_dir / "plan.md")
            if not plan_path.exists() or not plan_path.is_file():
                raw_items[key] = (track, item_id, "ERROR", (), None, "missing plan.md", ())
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
                    (),
                )
                continue

            plan_sha = full_sha[:8].lower()
            plan_headers = _parse_headers(plan_text)
            depends_on = _parse_depends_on(plan_headers.get("depends-on", ""))
            owns, owns_err = _parse_owns(plan_headers.get("owns", ""))
            if owns_err is not None:
                raw_items[key] = (track, item_id, "ERROR", depends_on, None, owns_err, ())
                continue

            run_files = _list_sorted_md_files(safe_root, item_dir / "runs")
            if not run_files:
                raw_items[key] = (
                    track,
                    item_id,
                    "READY",
                    depends_on,
                    None,
                    f"plan={plan_sha}",
                    owns,
                )
                continue

            latest_run = run_files[-1]
            run_text = read_text_utf8(
                latest_run, root=safe_root, allow_bom=True, refuse_hardlink=True
            )
            headers = _parse_headers(run_text)
            receipt_rel_path = latest_run.relative_to(safe_root).as_posix()
            status, detail = _evaluate_plan_run(
                safe_root,
                is_lab=is_lab,
                has_git=has_git,
                is_shallow=is_shallow,
                commit_check=commit_check,
                receipt_rel_path=receipt_rel_path,
                plan_sha=plan_sha,
                headers=headers,
                latest_name=latest_run.name,
            )
            raw_items[key] = (
                track,
                item_id,
                status,
                depends_on,
                latest_run.name,
                detail,
                owns,
            )

    known_keys = set(raw_items) | set(log_statuses)
    resolved_deps_by_key: dict[str, tuple[str, ...]] = {}
    dep_errors_by_key: dict[str, tuple[list[str], list[str]]] = {}
    for key, (track, _item_id, _status, deps, _latest, _detail, _owns) in raw_items.items():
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
    resolved_items: dict[
        str, tuple[str, str, TrackStatus, tuple[str, ...], str | None, str, tuple[str, ...]]
    ] = {}
    for key in sorted(raw_items):
        track, item_id, status, deps, latest_entry, detail, owns = raw_items[key]
        if key in cycle_keys:
            resolved_items[key] = (
                track,
                item_id,
                "ERROR",
                deps,
                latest_entry,
                "Depends-On cycle detected",
                owns,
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
                owns,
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
                owns,
            )
            continue
        resolved_items[key] = (track, item_id, status, deps, latest_entry, detail, owns)

    reports: list[TrackItemReport] = []
    for key in sorted(resolved_items):
        track, item_id, status, deps, latest_entry, detail, owns = resolved_items[key]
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
                owns=owns,
            )
        )
    return reports


def _inspect_log_track(
    safe_root: Path,
    track_dir: Path,
    *,
    track: str,
    has_git: bool,
    is_shallow: bool,
    commit_check: CommitCheckPolicy,
) -> list[TrackItemReport]:
    if not track_dir.exists():
        return []
    safe_track = ensure_within_root(safe_root, track_dir)
    if not safe_track.is_dir():
        raise SafetyError(
            f"{TRACKS_DIR_REL_PATH}/{track} is not a directory.",
            fix=f"Replace {TRACKS_DIR_REL_PATH}/{track} with a regular directory.",
        )

    item_dirs: list[Path] = []
    by_lower: dict[str, list[str]] = {}
    for entry in sorted(safe_track.iterdir(), key=lambda path: path.name):
        item_dir = ensure_within_root(safe_root, entry)
        if not item_dir.is_dir():
            continue
        item_dirs.append(item_dir)
        by_lower.setdefault(item_dir.name.lower(), []).append(item_dir.name)
    colliding = {
        name: sorted(names)
        for names in by_lower.values()
        if len(names) > 1
        for name in names
    }

    reports: list[TrackItemReport] = []
    for item_dir in item_dirs:
        item_id = item_dir.name
        if item_id in colliding:
            reports.append(
                TrackItemReport(
                    item_id=item_id,
                    track=track,
                    status="ERROR",
                    detail=(
                        f"Case-colliding track item IDs: {', '.join(colliding[item_id])} "
                        "(unsafe on Windows/macOS)"
                    ),
                )
            )
            continue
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
        owns: tuple[str, ...] = ()
        owns_err: str | None = None
        for doc_path in docs:
            doc_text = read_text_utf8(
                doc_path, root=safe_root, allow_bom=True, refuse_hardlink=True
            )
            if _has_forbidden_status_line(doc_text):
                bad_doc = doc_path.name
                break
            if not owns and owns_err is None:
                doc_headers = _parse_headers(doc_text)
                owns, owns_err = _parse_owns(doc_headers.get("owns", ""))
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
        if owns_err is not None:
            reports.append(
                TrackItemReport(
                    item_id=item_id,
                    track=track,
                    status="ERROR",
                    detail=owns_err,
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
                    owns=owns,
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
                    owns=owns,
                )
            )
        elif step_type in _TERMINAL_STEP_TYPES:
            if commit.lower() not in _EMPTY_MARKERS:
                receipt_rel_path = latest_step.relative_to(safe_root).as_posix()
                ok, reason = _check_commit_status(
                    safe_root,
                    commit,
                    has_git=has_git,
                    is_shallow=is_shallow,
                    commit_check=commit_check,
                    receipt_rel_path=receipt_rel_path,
                )
                if ok:
                    reports.append(
                        TrackItemReport(
                            item_id=item_id,
                            track=track,
                            status="DONE",
                            latest_entry=latest_name,
                            detail=f"{step_type}, commit={commit[:7]}, actor={actor}",
                            owns=owns,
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
                            owns=owns,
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
                        owns=owns,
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
                    owns=owns,
                )
            )
    return reports


def inspect_tracks(
    repo_root: Path,
    tracks_config: TracksConfig | None = None,
    *,
    commit_check: CommitCheckPolicy = "ancestor",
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
    is_shallow = has_git and is_shallow_repo(safe_root)
    log_reports: list[TrackItemReport] = []
    for track in cfg.log_tracks:
        log_reports.extend(
            _inspect_log_track(
                safe_root,
                tracks_root / track,
                track=track,
                has_git=has_git,
                is_shallow=is_shallow,
                commit_check=commit_check,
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
        is_shallow=is_shallow,
        commit_check=commit_check,
        log_status_by_key=log_status_by_key,
    )
    reports.extend(log_reports)
    reports.sort(key=lambda item: (item.track, item.item_id))
    return reports
