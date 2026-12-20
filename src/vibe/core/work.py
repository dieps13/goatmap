"""Local work-ledger inspection deriving plan status from runs/ and git."""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from vibe.core.fs import ensure_within_root, read_text_utf8, sha256_file
from vibe.core.git_utils import commit_exists, is_git_repo
from vibe.core.models import STATE_DIR, ConfigError, GitError

WORK_DIR = "work"
WorkItemStatus = Literal["PENDING", "IN_PROGRESS", "STALE", "DONE"]

_FENCE_BLOCK_RE = re.compile(r"```.*?```", re.DOTALL)
_PLAN_STATUS_RE = re.compile(r"^\s*-\s*\*\*Status:\*\*", re.IGNORECASE | re.MULTILINE)
_RUN_HEADER_RE = re.compile(
    r"^\s*-\s*\*\*(Plan|Plan-SHA|Member|Actor|Result|Commit|Checks):\*\*\s*(.+?)\s*$",
    re.IGNORECASE | re.MULTILINE,
)
_VALID_RESULTS = frozenset({"pass", "fail", "error"})
_UNCOMMITTED_MARKERS = frozenset({"", "none", "pending", "-"})
_COORDINATOR_ACTORS = frozenset({"coordinator", "solo"})


@dataclass(frozen=True, slots=True)
class RunRecord:
    """Parsed 7-line metadata header from a .vibe/work run summary."""

    rel_path: str
    plan_sha: str
    member: str
    actor: str
    result: str
    commit: str
    checks: str


@dataclass(frozen=True, slots=True)
class WorkItemReport:
    """Derived status and integrity issues for a single local plan.md."""

    work_id: str
    plan_rel: str
    plan_sha: str
    status: WorkItemStatus
    latest_actor: str | None
    latest_commit: str | None
    issues: tuple[tuple[str, str, str], ...] = ()


def _iter_plan_paths(safe_root: Path, directory: Path) -> list[Path]:
    plans: list[Path] = []
    for entry in sorted(directory.iterdir(), key=lambda path: path.name):
        checked = ensure_within_root(safe_root, entry)
        if checked.is_dir():
            plans.extend(_iter_plan_paths(safe_root, checked))
        elif checked.is_file() and checked.name == "plan.md":
            plans.append(checked)
    return plans


def _parse_run_record(safe_root: Path, run_path: Path) -> RunRecord | None:
    run_rel = run_path.relative_to(safe_root).as_posix()
    text = read_text_utf8(run_path, root=safe_root, allow_bom=True)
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
    )


def inspect_work_dir(repo_root: Path) -> list[WorkItemReport]:
    """Inspect .vibe/work plans and derive PENDING, IN_PROGRESS, STALE, or DONE."""
    safe_root = ensure_within_root(repo_root, repo_root)
    work_root = ensure_within_root(safe_root, safe_root / STATE_DIR / WORK_DIR)
    if not work_root.exists():
        return []
    if not work_root.is_dir():
        raise ConfigError(
            f"{STATE_DIR}/{WORK_DIR} is not a directory.",
            fix=f"Replace {STATE_DIR}/{WORK_DIR} with a regular directory.",
        )

    plan_paths = _iter_plan_paths(safe_root, work_root)
    plan_paths.sort(key=lambda path: path.relative_to(work_root).as_posix())
    reports: list[WorkItemReport] = []
    git_repo_checked = False
    is_repo = False

    for plan_path in plan_paths:
        plan_rel = plan_path.relative_to(safe_root).as_posix()
        work_id = plan_path.parent.relative_to(work_root).as_posix()
        plan_text = read_text_utf8(plan_path, root=safe_root, allow_bom=True)
        plan_sha = sha256_file(plan_path, root=safe_root)[:8]
        issues: list[tuple[str, str, str]] = []

        stripped = _FENCE_BLOCK_RE.sub("", plan_text)
        if _PLAN_STATUS_RE.search(stripped):
            issues.append(
                (
                    "plan-has-status",
                    f"{plan_rel} must not contain a Status line (plan.md is immutable)",
                    f"Remove '- **Status:**' from {plan_rel}; status is derived from runs/ + git",
                )
            )

        runs_dir = plan_path.parent / "runs"
        run_files: list[Path] = []
        valid_runs: list[RunRecord] = []
        if runs_dir.exists():
            safe_runs_dir = ensure_within_root(safe_root, runs_dir)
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
                if commit_val.lower() in _UNCOMMITTED_MARKERS:
                    status = "IN_PROGRESS"
                else:
                    if not git_repo_checked:
                        is_repo = is_git_repo(safe_root)
                        git_repo_checked = True
                    if not is_repo:
                        raise GitError(
                            "Target directory is not inside a git repository.",
                            fix="Run 'vibe doctor --work' inside a git repository.",
                        )
                    if commit_exists(safe_root, commit_val):
                        status = "DONE"
                    else:
                        status = "IN_PROGRESS"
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
            )
        )
    return reports
