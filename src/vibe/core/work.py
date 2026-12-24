"""Append-only vibe/works/{build,debug}/ inspection and derived work states."""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from vibe.core.fs import ensure_within_root, read_text_and_sha256, read_text_utf8
from vibe.core.git_utils import commit_exists, is_git_repo
from vibe.core.models import WORKS_DIR_REL_PATH, SafetyError

WorkTrack = Literal["build", "debug"]
WorkStatus = Literal[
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
_VALID_NOTE_TYPES = frozenset({"repro", "hypothesis", "fix", "verified", "wontfix"})
_EMPTY_MARKERS = frozenset({"", "-", "none"})


@dataclass(frozen=True, slots=True)
class WorkItemReport:
    """Derived state for a single vibe/works/{build,debug}/ item."""

    work_id: str
    track: WorkTrack
    status: WorkStatus
    depends_on: tuple[str, ...] = ()
    latest_entry: str | None = None
    detail: str = ""

    def to_dict(self) -> dict[str, object]:
        """Serialize work item report into a JSON-compatible dictionary."""
        return {
            "work_id": self.work_id,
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
    color: dict[str, int] = {work_id: 0 for work_id in deps_by_id}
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


def _inspect_build_items(
    safe_root: Path,
    build_dir: Path,
    *,
    has_git: bool,
) -> list[WorkItemReport]:
    if not build_dir.exists():
        return []
    safe_build = ensure_within_root(safe_root, build_dir)
    if not safe_build.is_dir():
        raise SafetyError(
            f"{WORKS_DIR_REL_PATH}/build is not a directory.",
            fix=f"Replace {WORKS_DIR_REL_PATH}/build with a regular directory.",
        )

    raw_items: dict[str, tuple[WorkStatus, tuple[str, ...], str | None, str]] = {}
    deps_by_id: dict[str, tuple[str, ...]] = {}

    for entry in sorted(safe_build.iterdir(), key=lambda path: path.name):
        item_dir = ensure_within_root(safe_root, entry)
        if not item_dir.is_dir():
            continue
        work_id = item_dir.name
        plan_path = ensure_within_root(safe_root, item_dir / "plan.md")
        if not plan_path.exists() or not plan_path.is_file():
            raw_items[work_id] = ("ERROR", (), None, "missing plan.md")
            deps_by_id[work_id] = ()
            continue

        plan_text, full_sha = read_text_and_sha256(
            plan_path, root=safe_root, allow_bom=True, refuse_hardlink=True
        )
        if _has_forbidden_status_line(plan_text):
            raw_items[work_id] = (
                "ERROR",
                (),
                None,
                "Status must not be written in plan.md; it is derived",
            )
            deps_by_id[work_id] = ()
            continue

        plan_sha = full_sha[:8].lower()
        plan_headers = _parse_headers(plan_text)
        depends_on = _parse_depends_on(plan_headers.get("depends-on", ""))
        deps_by_id[work_id] = depends_on

        run_files = _list_sorted_md_files(safe_root, item_dir / "runs")
        if not run_files:
            raw_items[work_id] = ("READY", depends_on, None, f"plan={plan_sha}")
            continue

        latest_run = run_files[-1]
        run_text = read_text_utf8(
            latest_run, root=safe_root, allow_bom=True, refuse_hardlink=True
        )
        headers = _parse_headers(run_text)
        rec_sha = headers.get("plan-sha", "").strip().strip("`").lower()
        result = headers.get("result", "").strip().strip("`").lower()
        commit = headers.get("commit", "").strip().strip("`")
        actor = headers.get("actor", "").strip().strip("`") or "unknown"
        latest_name = latest_run.name

        if not rec_sha or rec_sha != plan_sha:
            raw_items[work_id] = (
                "STALE",
                depends_on,
                latest_name,
                f"Plan-SHA mismatch ({rec_sha or 'missing'} != {plan_sha})",
            )
        elif result not in _VALID_RESULTS:
            raw_items[work_id] = (
                "ERROR",
                depends_on,
                latest_name,
                f"invalid Result '{result or 'missing'}' in {latest_name}",
            )
        elif result == "pass" and commit.lower() not in _EMPTY_MARKERS:
            if has_git and commit_exists(safe_root, commit):
                raw_items[work_id] = (
                    "DONE",
                    depends_on,
                    latest_name,
                    f"plan={plan_sha}, commit={commit[:7]}, actor={actor}",
                )
            else:
                raw_items[work_id] = (
                    "IN_PROGRESS",
                    depends_on,
                    latest_name,
                    f"commit '{commit}' not found in git",
                )
        else:
            raw_items[work_id] = (
                "IN_PROGRESS",
                depends_on,
                latest_name,
                f"result={result}, actor={actor}",
            )

    cycle_ids = _detect_build_cycles(deps_by_id)
    reports: list[WorkItemReport] = []
    for work_id in sorted(raw_items):
        status, deps, latest_entry, detail = raw_items[work_id]
        if work_id in cycle_ids:
            reports.append(
                WorkItemReport(
                    work_id=work_id,
                    track="build",
                    status="ERROR",
                    depends_on=deps,
                    latest_entry=latest_entry,
                    detail="Depends-On cycle detected",
                )
            )
            continue

        missing_deps = [dep for dep in deps if dep not in raw_items]
        if missing_deps:
            reports.append(
                WorkItemReport(
                    work_id=work_id,
                    track="build",
                    status="ERROR",
                    depends_on=deps,
                    latest_entry=latest_entry,
                    detail=f"unknown Depends-On: {', '.join(missing_deps)}",
                )
            )
            continue

        if status == "READY":
            unmet = [dep for dep in deps if raw_items[dep][0] != "DONE"]
            if unmet:
                status = "BLOCKED"
                detail = f"waiting on {', '.join(unmet)}"

        reports.append(
            WorkItemReport(
                work_id=work_id,
                track="build",
                status=status,
                depends_on=deps,
                latest_entry=latest_entry,
                detail=detail,
            )
        )
    return reports


def _inspect_debug_items(
    safe_root: Path,
    debug_dir: Path,
    *,
    has_git: bool,
) -> list[WorkItemReport]:
    if not debug_dir.exists():
        return []
    safe_debug = ensure_within_root(safe_root, debug_dir)
    if not safe_debug.is_dir():
        raise SafetyError(
            f"{WORKS_DIR_REL_PATH}/debug is not a directory.",
            fix=f"Replace {WORKS_DIR_REL_PATH}/debug with a regular directory.",
        )

    reports: list[WorkItemReport] = []
    for entry in sorted(safe_debug.iterdir(), key=lambda path: path.name):
        item_dir = ensure_within_root(safe_root, entry)
        if not item_dir.is_dir():
            continue
        work_id = item_dir.name
        issue_path = ensure_within_root(safe_root, item_dir / "issue.md")
        if not issue_path.exists() or not issue_path.is_file():
            reports.append(
                WorkItemReport(
                    work_id=work_id,
                    track="debug",
                    status="ERROR",
                    detail="missing issue.md",
                )
            )
            continue

        issue_text = read_text_utf8(
            issue_path, root=safe_root, allow_bom=True, refuse_hardlink=True
        )
        if _has_forbidden_status_line(issue_text):
            reports.append(
                WorkItemReport(
                    work_id=work_id,
                    track="debug",
                    status="ERROR",
                    detail="Status must not be written in issue.md; it is derived",
                )
            )
            continue

        note_files = _list_sorted_md_files(safe_root, item_dir / "notes")
        if not note_files:
            reports.append(
                WorkItemReport(
                    work_id=work_id,
                    track="debug",
                    status="OPEN",
                    detail="no notes yet",
                )
            )
            continue

        latest_note = note_files[-1]
        note_text = read_text_utf8(
            latest_note, root=safe_root, allow_bom=True, refuse_hardlink=True
        )
        headers = _parse_headers(note_text)
        note_type = headers.get("type", "").strip().strip("`").lower()
        commit = headers.get("commit", "").strip().strip("`")
        actor = headers.get("actor", "").strip().strip("`") or "unknown"
        latest_name = latest_note.name

        if note_type not in _VALID_NOTE_TYPES:
            reports.append(
                WorkItemReport(
                    work_id=work_id,
                    track="debug",
                    status="ERROR",
                    latest_entry=latest_name,
                    detail=f"invalid or missing Type '{note_type}' in {latest_name}",
                )
            )
        elif note_type == "wontfix":
            reports.append(
                WorkItemReport(
                    work_id=work_id,
                    track="debug",
                    status="DONE",
                    latest_entry=latest_name,
                    detail=f"wontfix, actor={actor}",
                )
            )
        elif note_type == "verified":
            if commit.lower() not in _EMPTY_MARKERS:
                if has_git and commit_exists(safe_root, commit):
                    reports.append(
                        WorkItemReport(
                            work_id=work_id,
                            track="debug",
                            status="DONE",
                            latest_entry=latest_name,
                            detail=f"verified, commit={commit[:7]}, actor={actor}",
                        )
                    )
                else:
                    reports.append(
                        WorkItemReport(
                            work_id=work_id,
                            track="debug",
                            status="INVESTIGATING",
                            latest_entry=latest_name,
                            detail=f"verified note references unknown commit '{commit}'",
                        )
                    )
            else:
                reports.append(
                    WorkItemReport(
                        work_id=work_id,
                        track="debug",
                        status="DONE",
                        latest_entry=latest_name,
                        detail=f"verified, actor={actor}",
                    )
                )
        else:
            reports.append(
                WorkItemReport(
                    work_id=work_id,
                    track="debug",
                    status="INVESTIGATING",
                    latest_entry=latest_name,
                    detail=f"type={note_type}, actor={actor}",
                )
            )
    return reports


def inspect_works(repo_root: Path) -> list[WorkItemReport]:
    """Inspect append-only vibe/works/{build,debug}/ and derive current statuses."""
    safe_root = ensure_within_root(repo_root, repo_root)
    works_root = ensure_within_root(safe_root, safe_root / WORKS_DIR_REL_PATH)
    if not works_root.exists():
        return []
    if not works_root.is_dir():
        raise SafetyError(
            f"{WORKS_DIR_REL_PATH} is not a directory.",
            fix=f"Replace {WORKS_DIR_REL_PATH} with a regular directory.",
        )

    has_git = is_git_repo(safe_root)
    reports = [
        *_inspect_build_items(safe_root, works_root / "build", has_git=has_git),
        *_inspect_debug_items(safe_root, works_root / "debug", has_git=has_git),
    ]
    reports.sort(key=lambda item: (item.track, item.work_id))
    return reports
