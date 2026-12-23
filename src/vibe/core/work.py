"""Local work-ledger inspection deriving plan status from runs/ and git."""

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from vibe.core.dag import DagNode, evaluate_work_dag, parse_plan_dag_headers
from vibe.core.evidence import (
    compute_workspace_content_sha256,
    verify_evidence,
)
from vibe.core.fs import ensure_within_root, read_text_and_sha256, read_text_utf8
from vibe.core.git_utils import (
    commit_exists,
    compute_commit_content_sha256,
    is_git_repo,
    list_repo_files,
)
from vibe.core.models import STATE_DIR, ConfigError, GitError, SafetyError
from vibe.core.triage import FINDINGS_FILENAME, UNCOMMITTED_MARKERS, validate_debug_triage

WORK_DIR = "work"
BUILD_TRACK = "build"
DEBUG_TRACK = "debug"
WorkTrack = Literal["build", "debug", "legacy"]
WorkItemStatus = Literal["PENDING", "BLOCKED", "READY", "IN_PROGRESS", "STALE", "DONE"]
_VALID_STATUSES: dict[str, WorkItemStatus] = {
    "PENDING": "PENDING",
    "BLOCKED": "BLOCKED",
    "READY": "READY",
    "IN_PROGRESS": "IN_PROGRESS",
    "STALE": "STALE",
    "DONE": "DONE",
}

_FENCE_MARKER_RE = re.compile(r"(`{3,}|~{3,})")
_LIST_ITEM_RE = re.compile(r"^( *)((?:[-*+]|\d+[.)])\s+)")
_PLAN_STATUS_RE = re.compile(r"^\s*-\s*\*\*Status:\*\*", re.IGNORECASE | re.MULTILINE)
_RUN_HEADER_RE = re.compile(
    r"^\s*-\s*\*\*(Plan|Plan-SHA|Member|Actor|Result|Commit|Checks|Evidence):\*\*\s*(.+?)\s*$",
    re.IGNORECASE | re.MULTILINE,
)
_VALID_RESULTS = frozenset({"pass", "fail", "error"})
_COORDINATOR_ACTORS = frozenset({"coordinator", "solo"})


@dataclass(frozen=True, slots=True)
class RunRecord:
    """Parsed metadata header from a .vibe/work run summary."""

    rel_path: str
    plan_sha: str
    member: str
    actor: str
    result: str
    commit: str
    checks: str
    evidence: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class WorkItemReport:
    """Derived status and integrity issues for a single local work item."""

    work_id: str
    plan_rel: str
    plan_sha: str
    status: WorkItemStatus
    latest_actor: str | None
    latest_commit: str | None
    issues: tuple[tuple[str, str, str], ...] = ()
    track: WorkTrack = "legacy"
    summary: str | None = None
    notes: tuple[tuple[str, str, str], ...] = ()
    depends_on: tuple[str, ...] = ()
    owns: tuple[str, ...] = ()


def _expand_leading_tabs(line: str) -> tuple[int, int]:
    """Return (visual_indent_col, raw_prefix_len) expanding leading tabs to 4-space stops."""
    col = 0
    idx = 0
    while idx < len(line):
        ch = line[idx]
        if ch == " ":
            col += 1
            idx += 1
        elif ch == "\t":
            col += 4 - (col % 4)
            idx += 1
        else:
            break
    return col, idx


def _is_escaped(text: str, index: int) -> bool:
    backslashes = 0
    pos = index - 1
    while pos >= 0 and text[pos] == "\\":
        backslashes += 1
        pos -= 1
    return backslashes % 2 == 1


def _find_closing_backticks(line: str, start: int, tick_len: int) -> int:
    pos = start
    length = len(line)
    while pos < length:
        if line[pos] != "`":
            pos += 1
            continue
        end = pos
        while end < length and line[end] == "`":
            end += 1
        if end - pos == tick_len:
            return pos
        pos = end
    return -1


def _strip_comments_on_line(line: str, in_comment: bool) -> tuple[str, bool]:
    """Replace HTML comment spans on one non-fenced line with spaces; respect inline code."""
    if not in_comment and "<!--" not in line:
        return line, False
    out: list[str] = []
    pos = 0
    length = len(line)
    while pos < length:
        if in_comment:
            end = line.find("-->", pos)
            if end == -1:
                out.append(" " * (length - pos))
                pos = length
            else:
                out.append(" " * (end + 3 - pos))
                pos = end + 3
                in_comment = False
            continue
        if line[pos] == "`" and not _is_escaped(line, pos):
            run_end = pos
            while run_end < length and line[run_end] == "`":
                run_end += 1
            tick_len = run_end - pos
            close = _find_closing_backticks(line, run_end, tick_len)
            if close == -1:
                out.append(line[pos:run_end])
                pos = run_end
            else:
                out.append(line[pos : close + tick_len])
                pos = close + tick_len
            continue
        if line.startswith("<!-->", pos):
            out.append("     ")
            pos += 5
            continue
        if line.startswith("<!--->", pos):
            out.append("      ")
            pos += 6
            continue
        if line.startswith("<!--", pos):
            end = line.find("-->", pos + 4)
            if end == -1:
                out.append(" " * (length - pos))
                pos = length
                in_comment = True
            else:
                out.append(" " * (end + 3 - pos))
                pos = end + 3
            continue
        out.append(line[pos])
        pos += 1
    return "".join(out), in_comment


def _strip_markdown_fences_and_comments(text: str) -> str:
    """Strip fenced code blocks (including tilde, tab, and list-indented) and HTML comments."""
    cleaned: list[str] = []
    list_indents: list[int] = []
    fence_char: str | None = None
    fence_len = 0
    fence_indent = 0
    in_comment = False

    for line in re.split(r"\r\n|\r|\n", text):
        if fence_char is not None:
            leading_col, prefix_len = _expand_leading_tabs(line)
            if fence_indent <= leading_col <= fence_indent + 3:
                tail = line[prefix_len:]
                run_len = len(tail) - len(tail.lstrip(fence_char))
                if run_len >= fence_len and tail[run_len:].strip() == "":
                    fence_char = None
                    fence_len = 0
                    fence_indent = 0
            cleaned.append("")
            continue

        if in_comment:
            sanitized, in_comment = _strip_comments_on_line(line, True)
            cleaned.append(sanitized)
            continue

        if line.strip() == "":
            cleaned.append(line)
            continue

        leading_col, prefix_len = _expand_leading_tabs(line)
        list_match = _LIST_ITEM_RE.match(line)
        if list_match is not None:
            while list_indents and leading_col < list_indents[-1]:
                list_indents.pop()
            base_indent = list_indents[-1] if list_indents else 0
            if leading_col <= base_indent + 3:
                list_indents.append(len(list_match.group(0)))
            sanitized, in_comment = _strip_comments_on_line(line, False)
            cleaned.append(sanitized)
            continue

        while list_indents and leading_col < list_indents[-1]:
            list_indents.pop()
        base_indent = list_indents[-1] if list_indents else 0
        if leading_col <= base_indent + 3:
            fence_match = _FENCE_MARKER_RE.match(line[prefix_len:])
            if fence_match is not None:
                marker = fence_match.group(1)
                rest = line[prefix_len + fence_match.end() :]
                if marker[0] != "`" or "`" not in rest:
                    fence_char = marker[0]
                    fence_len = len(marker)
                    fence_indent = leading_col
                    cleaned.append("")
                    continue
        sanitized, in_comment = _strip_comments_on_line(line, False)
        cleaned.append(sanitized)
    return "\n".join(cleaned)


def _refuse_git_entry(checked: Path) -> None:
    if checked.name.lower() == ".git":
        raise SafetyError(
            f"Refusing to read work ledger under .git: {checked}",
            fix="Remove .git directories from .vibe/work/.",
        )


def _iter_plan_paths(safe_root: Path, directory: Path) -> list[Path]:
    plans: list[Path] = []
    for entry in sorted(directory.iterdir(), key=lambda path: path.name):
        checked = ensure_within_root(safe_root, entry)
        _refuse_git_entry(checked)
        if checked.is_dir():
            plans.extend(_iter_plan_paths(safe_root, checked))
        elif checked.is_file() and checked.name == "plan.md":
            plans.append(checked)
    return plans


def _parse_evidence_ids(raw: str) -> tuple[str, ...]:
    cleaned = raw.strip()
    if not cleaned or cleaned.lower() in UNCOMMITTED_MARKERS:
        return ()
    parts = [part.strip() for part in cleaned.split(",")]
    return tuple(part for part in parts if part and part.lower() not in UNCOMMITTED_MARKERS)


def _parse_run_record(safe_root: Path, run_path: Path) -> RunRecord | None:
    run_rel = run_path.relative_to(safe_root).as_posix()
    text = read_text_utf8(run_path, root=safe_root, allow_bom=True, refuse_hardlink=True)
    fields: dict[str, str] = {}
    for match in _RUN_HEADER_RE.finditer(text):
        key = match.group(1).lower()
        if key not in fields:
            fields[key] = match.group(2).strip()

    plan_sha = fields.get("plan-sha", "")
    actor = fields.get("actor", "")
    result = fields.get("result", "").lower()
    if not plan_sha or not actor or result not in _VALID_RESULTS:
        return None
    return RunRecord(
        rel_path=run_rel,
        plan_sha=plan_sha,
        member=fields.get("member", ""),
        actor=actor,
        result=result,
        commit=fields.get("commit", "none"),
        checks=fields.get("checks", ""),
        evidence=_parse_evidence_ids(fields.get("evidence", "")),
    )


def inspect_work_dir(repo_root: Path) -> list[WorkItemReport]:
    """Inspect .vibe/work items and derive PENDING/BLOCKED/READY/IN_PROGRESS/STALE/DONE."""
    safe_root = ensure_within_root(repo_root, repo_root)
    work_root = ensure_within_root(safe_root, safe_root / STATE_DIR / WORK_DIR)
    if not work_root.exists():
        return []
    if not work_root.is_dir():
        raise ConfigError(
            f"{STATE_DIR}/{WORK_DIR} is not a directory.",
            fix=f"Replace {STATE_DIR}/{WORK_DIR} with a regular directory.",
        )

    top_entries = sorted(work_root.iterdir(), key=lambda path: path.name)
    plan_entries: list[tuple[Path, WorkTrack]] = []
    debug_dirs: list[Path] = []
    for entry in top_entries:
        checked = ensure_within_root(safe_root, entry)
        _refuse_git_entry(checked)
        track_name = checked.name.lower() if os.name == "nt" else checked.name
        if track_name == DEBUG_TRACK:
            if not checked.is_dir():
                raise ConfigError(
                    f"{STATE_DIR}/{WORK_DIR}/{DEBUG_TRACK} is not a directory.",
                    fix=f"Replace {STATE_DIR}/{WORK_DIR}/{DEBUG_TRACK} with a regular directory.",
                )
            for debug_entry in sorted(checked.iterdir(), key=lambda path: path.name):
                safe_debug_dir = ensure_within_root(safe_root, debug_entry)
                _refuse_git_entry(safe_debug_dir)
                if safe_debug_dir.is_dir():
                    debug_dirs.append(safe_debug_dir)
        elif track_name == BUILD_TRACK:
            if not checked.is_dir():
                raise ConfigError(
                    f"{STATE_DIR}/{WORK_DIR}/{BUILD_TRACK} is not a directory.",
                    fix=f"Replace {STATE_DIR}/{WORK_DIR}/{BUILD_TRACK} with a regular directory.",
                )
            for plan_path in _iter_plan_paths(safe_root, checked):
                plan_entries.append((plan_path, "build"))
        elif checked.is_dir():
            for plan_path in _iter_plan_paths(safe_root, checked):
                plan_entries.append((plan_path, "legacy"))
        elif checked.is_file() and checked.name == "plan.md":
            plan_entries.append((checked, "legacy"))

    reports: list[WorkItemReport] = []
    git_repo_checked = False
    is_repo = False
    cached_workspace_sha: str | None = None
    cached_commit_shas: dict[str, str] = {}

    def _require_git_repo() -> None:
        nonlocal git_repo_checked, is_repo
        if not git_repo_checked:
            is_repo = is_git_repo(safe_root)
            git_repo_checked = True
        if not is_repo:
            raise GitError(
                "Target directory is not inside a git repository.",
                fix="Run 'vibe doctor --work' inside a git repository.",
            )

    def _get_workspace_sha() -> str:
        nonlocal cached_workspace_sha
        if cached_workspace_sha is None:
            _require_git_repo()
            cached_workspace_sha = compute_workspace_content_sha256(safe_root)
        return cached_workspace_sha

    def _get_commit_sha(commit_ref: str) -> str:
        cached = cached_commit_shas.get(commit_ref)
        if cached is None:
            cached = compute_commit_content_sha256(safe_root, commit_ref)
            cached_commit_shas[commit_ref] = cached
        return cached

    for debug_dir in debug_dirs:
        work_id = debug_dir.relative_to(work_root).as_posix()
        tsv_path = ensure_within_root(safe_root, debug_dir / FINDINGS_FILENAME)
        if not tsv_path.exists():
            reports.append(
                WorkItemReport(
                    work_id=work_id,
                    plan_rel=debug_dir.relative_to(safe_root).as_posix(),
                    plan_sha="",
                    status="PENDING",
                    latest_actor=None,
                    latest_commit=None,
                    issues=(),
                    track="debug",
                    summary="no findings.tsv",
                    notes=(),
                )
            )
            continue
        if not tsv_path.is_file():
            tsv_rel = tsv_path.relative_to(safe_root).as_posix()
            raise ConfigError(
                f"{tsv_rel} is not a regular file.",
                fix=f"Replace {tsv_rel} with a regular UTF-8 LF tab-separated file.",
            )
        triage_res = validate_debug_triage(
            safe_root,
            debug_dir,
            get_workspace_sha=_get_workspace_sha,
            get_commit_sha=_get_commit_sha,
            require_git_repo=_require_git_repo,
        )
        reports.append(
            WorkItemReport(
                work_id=work_id,
                plan_rel=tsv_path.relative_to(safe_root).as_posix(),
                plan_sha=triage_res.tsv_sha,
                status=triage_res.status,
                latest_actor=None,
                latest_commit=None,
                issues=triage_res.issues,
                track="debug",
                summary=triage_res.summary,
                notes=triage_res.notes,
            )
        )

    for plan_path, track in plan_entries:
        plan_rel = plan_path.relative_to(safe_root).as_posix()
        work_id = plan_path.parent.relative_to(work_root).as_posix()
        plan_text, plan_digest = read_text_and_sha256(
            plan_path,
            root=safe_root,
            allow_bom=True,
            refuse_hardlink=True,
        )
        plan_sha = plan_digest[:8]
        issues: list[tuple[str, str, str]] = []

        stripped = _strip_markdown_fences_and_comments(plan_text)
        depends_on, owns = parse_plan_dag_headers(
            stripped,
            work_id=work_id,
            plan_rel=plan_rel,
        )
        if _PLAN_STATUS_RE.search(stripped):
            issues.append(
                (
                    "plan-has-status",
                    f"{plan_rel} must not contain a Status line (plan.md is immutable)",
                    f"Remove '- **Status:**' from {plan_rel}; status is derived from runs/ + git",
                )
            )

        runs_dir = plan_path.parent / "runs"
        safe_runs_dir = ensure_within_root(safe_root, runs_dir)
        run_files: list[Path] = []
        valid_runs: list[RunRecord] = []
        if safe_runs_dir.exists():
            if not safe_runs_dir.is_dir():
                raise ConfigError(
                    f"{safe_runs_dir.relative_to(safe_root).as_posix()} is not a directory.",
                    fix="Replace the runs entry with a regular directory.",
                )
            for entry in sorted(safe_runs_dir.iterdir(), key=lambda path: path.name):
                checked = ensure_within_root(safe_root, entry)
                if checked.is_file() and checked.suffix.lower() == ".md":
                    run_files.append(checked)
                    record = _parse_run_record(safe_root, checked)
                    if record is None:
                        run_rel = checked.relative_to(safe_root).as_posix()
                        issues.append(
                            (
                                "work-invalid-run",
                                f"Malformed run header in {run_rel}",
                                (
                                    "Include 7-line header (Plan, Plan-SHA, Member, Actor, "
                                    f"Result, Commit, Checks) in {run_rel}"
                                ),
                            )
                        )
                    else:
                        valid_runs.append(record)

        status: WorkItemStatus
        latest_actor: str | None = None
        latest_commit: str | None = None

        if not run_files:
            status = "PENDING"
        elif not valid_runs:
            status = "IN_PROGRESS"
        else:
            coord_runs = [
                rec for rec in valid_runs if rec.actor.lower() in _COORDINATOR_ACTORS
            ]
            latest = coord_runs[-1] if coord_runs else valid_runs[-1]
            latest_actor = latest.actor
            latest_commit = latest.commit
            rec_sha = latest.plan_sha.strip().lower()[:8]

            if rec_sha != plan_sha:
                status = "STALE"
                issues.append(
                    (
                        "work-stale",
                        f"Plan-SHA mismatch ({rec_sha} != {plan_sha}) in {latest.rel_path}",
                        f"Re-run or record a fresh run summary matching Plan-SHA {plan_sha}",
                    )
                )
            elif (
                latest.actor.lower() in _COORDINATOR_ACTORS
                and latest.result.lower() == "pass"
            ):
                commit_val = latest.commit.strip()
                is_uncommitted = commit_val.lower() in UNCOMMITTED_MARKERS
                commit_valid = False
                if not is_uncommitted:
                    _require_git_repo()
                    if commit_exists(safe_root, commit_val):
                        commit_valid = True
                    else:
                        issues.append(
                            (
                                "work-missing-commit",
                                (
                                    f"Recorded commit '{commit_val}' in {latest.rel_path} "
                                    "not found in git"
                                ),
                                (
                                    f"Update Commit in {latest.rel_path} to an existing "
                                    "git commit SHA"
                                ),
                            )
                        )

                evidence_issues: list[tuple[str, str, str]] = []
                if track == "build" and not latest.evidence:
                    evidence_issues.append(
                        (
                            "evidence-missing",
                            f"Build run {latest.rel_path} is missing an Evidence header",
                            (
                                "Run 'vibe check --stage full --record <work-dir>' "
                                f"and add '- **Evidence:** <id>' to {latest.rel_path}"
                            ),
                        )
                    )
                elif latest.evidence:
                    expected_sha: str | None = None
                    if is_uncommitted:
                        expected_sha = _get_workspace_sha()
                    elif commit_valid:
                        expected_sha = _get_commit_sha(commit_val)

                    has_valid_green = False
                    for ev_id in latest.evidence:
                        rec, ev_errs = verify_evidence(
                            safe_root,
                            plan_path.parent,
                            ev_id,
                            expected_content_sha256=expected_sha,
                        )
                        evidence_issues.extend(ev_errs)
                        if rec is not None and rec.kind == "fail":
                            evidence_issues.append(
                                (
                                    "evidence-failed",
                                    f"Run {latest.rel_path} references failing evidence {rec.id}",
                                    (
                                        "Replace diagnostic fail evidence with passing green "
                                        "(and optional red) evidence"
                                    ),
                                )
                            )
                        elif rec is not None and rec.kind == "green" and not ev_errs:
                            has_valid_green = True
                    if not has_valid_green and not evidence_issues:
                        evidence_issues.append(
                            (
                                "evidence-failed",
                                (
                                    f"Run {latest.rel_path} has no passing green evidence "
                                    f"({', '.join(latest.evidence)})"
                                ),
                                (
                                    "Run 'vibe check --stage full --record <work-dir>' "
                                    "and reference the passing green evidence ID"
                                ),
                            )
                        )

                issues.extend(evidence_issues)
                if any(rule == "evidence-stale" for rule, _, _ in evidence_issues):
                    status = "STALE"
                elif commit_valid and not evidence_issues:
                    status = "DONE"
                else:
                    status = "IN_PROGRESS"
            else:
                status = "IN_PROGRESS"

        reports.append(
            WorkItemReport(
                work_id=work_id,
                plan_rel=plan_rel,
                plan_sha=plan_sha,
                status=status,
                latest_actor=latest_actor,
                latest_commit=latest_commit,
                issues=tuple(issues),
                track=track,
                depends_on=depends_on,
                owns=owns,
            )
        )

    dag_nodes = [
        DagNode(
            work_id=report.work_id,
            base_status=report.status,
            track=report.track,
            depends_on=report.depends_on,
            owns=report.owns,
        )
        for report in reports
    ]
    owners_count = sum(
        1
        for node in dag_nodes
        if node.owns and node.base_status in {"PENDING", "IN_PROGRESS"}
    )
    repo_files: list[str] = []
    if owners_count >= 2:
        if not git_repo_checked:
            is_repo = is_git_repo(safe_root)
            git_repo_checked = True
        if is_repo:
            repo_files = list_repo_files(safe_root)

    dag_eval = evaluate_work_dag(dag_nodes, repo_files=repo_files)
    final_reports: list[WorkItemReport] = []
    for report in reports:
        derived_status = _VALID_STATUSES.get(dag_eval.statuses[report.work_id], report.status)
        extra_issues = tuple(dag_eval.overlap_issues.get(report.work_id, ()))
        if derived_status != report.status or extra_issues:
            final_reports.append(
                WorkItemReport(
                    work_id=report.work_id,
                    plan_rel=report.plan_rel,
                    plan_sha=report.plan_sha,
                    status=derived_status,
                    latest_actor=report.latest_actor,
                    latest_commit=report.latest_commit,
                    issues=(*report.issues, *extra_issues),
                    track=report.track,
                    summary=report.summary,
                    notes=report.notes,
                    depends_on=report.depends_on,
                    owns=report.owns,
                )
            )
        else:
            final_reports.append(report)
    final_reports.sort(key=lambda report: report.work_id)
    return final_reports
