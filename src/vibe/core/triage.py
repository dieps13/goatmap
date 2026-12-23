"""Append-only findings.tsv parser and debug-track triage validator."""

import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from vibe.core.evidence import verify_evidence
from vibe.core.fs import ensure_within_root, read_text_and_sha256
from vibe.core.git_utils import commit_exists
from vibe.core.models import ConfigError

FINDINGS_FILENAME = "findings.tsv"
FINDINGS_HEADER: tuple[str, ...] = (
    "id",
    "severity",
    "source",
    "location",
    "summary",
    "decision",
    "reason",
    "evidence",
    "commit",
)
TriageSeverity = Literal["HIGH", "MEDIUM", "LOW"]
TriageDecision = Literal["open", "fixed", "deferred", "rejected"]
DebugTriageStatus = Literal["PENDING", "IN_PROGRESS", "STALE", "DONE"]

UNCOMMITTED_MARKERS = frozenset({"", "none", "pending", "-"})
_FORMULA_PREFIXES = ("=", "+", "-", "@")
_LEADING_CONTROL_OR_SPACE_RE = re.compile(r"^[\s\x00-\x1f\x7f]+")
_SEVERITY_MAP: dict[str, TriageSeverity] = {
    "HIGH": "HIGH",
    "MEDIUM": "MEDIUM",
    "LOW": "LOW",
}
_DECISION_MAP: dict[str, TriageDecision] = {
    "open": "open",
    "fixed": "fixed",
    "deferred": "deferred",
    "rejected": "rejected",
}
_EXPECTED_COLS = len(FINDINGS_HEADER)
_HEADER_DISPLAY = "\\t".join(FINDINGS_HEADER)
_IssueTuple = tuple[str, str, str]


@dataclass(frozen=True, slots=True)
class TriageRow:
    """Validated data row parsed from findings.tsv."""

    line: int
    id: str
    severity: TriageSeverity
    source: str
    location: str
    summary: str
    decision: TriageDecision
    reason: str
    evidence: tuple[str, ...]
    commit: str


@dataclass(frozen=True, slots=True)
class DebugTriageResult:
    """Aggregated status, summary, blocking issues, and notes for a debug item."""

    status: DebugTriageStatus
    summary: str
    issues: tuple[_IssueTuple, ...]
    notes: tuple[_IssueTuple, ...]
    tsv_sha: str = ""


def _display_path(safe_root: Path, path: Path) -> str:
    return path.relative_to(safe_root).as_posix()


def _has_formula_prefix(value: str) -> bool:
    return _LEADING_CONTROL_OR_SPACE_RE.sub("", value).startswith(_FORMULA_PREFIXES)


def _parse_findings_with_sha(
    repo_root: Path,
    tsv_path: Path,
) -> tuple[list[TriageRow], list[_IssueTuple], str]:
    """Parse and validate a UTF-8 LF findings.tsv file from a single read."""
    safe_root = ensure_within_root(repo_root, repo_root)
    safe_tsv = ensure_within_root(safe_root, tsv_path)
    tsv_rel = _display_path(safe_root, safe_tsv)
    if safe_tsv.exists() and not safe_tsv.is_file():
        raise ConfigError(
            f"{tsv_rel} is not a regular file.",
            fix=f"Replace {tsv_rel} with a regular UTF-8 LF tab-separated file.",
        )

    text, tsv_digest = read_text_and_sha256(
        safe_tsv,
        root=safe_root,
        allow_bom=False,
        refuse_hardlink=True,
    )
    tsv_sha = tsv_digest[:8]

    if text.startswith("\ufeff"):
        return (
            [],
            [
                (
                    "triage-invalid",
                    f"{tsv_rel} must not contain a UTF-8 BOM",
                    f"Re-save {tsv_rel} as UTF-8 without BOM",
                )
            ],
            tsv_sha,
        )
    if "\r" in text:
        return (
            [],
            [
                (
                    "triage-invalid",
                    "findings.tsv must use LF line endings",
                    f"Convert line endings in {tsv_rel} from CRLF/CR to LF",
                )
            ],
            tsv_sha,
        )
    if text == "" or text == "\n":
        return (
            [],
            [
                (
                    "triage-invalid",
                    "Missing required header row in findings.tsv",
                    f"Add header row '{_HEADER_DISPLAY}' to {tsv_rel}",
                )
            ],
            tsv_sha,
        )

    trimmed = text[:-1] if text.endswith("\n") else text
    lines = trimmed.split("\n")
    header_cols = tuple(lines[0].split("\t"))
    if header_cols != FINDINGS_HEADER:
        return (
            [],
            [
                (
                    "triage-invalid",
                    f"Invalid header row in {tsv_rel}:1",
                    f"Use exact header '{_HEADER_DISPLAY}'",
                )
            ],
            tsv_sha,
        )

    rows: list[TriageRow] = []
    issues: list[_IssueTuple] = []
    seen_ids: set[str] = set()

    for line_no, raw_line in enumerate(lines[1:], start=2):
        cols = raw_line.split("\t")
        if len(cols) != _EXPECTED_COLS:
            issues.append(
                (
                    "triage-invalid",
                    f"{tsv_rel}:{line_no} expected {_EXPECTED_COLS} columns, got {len(cols)}",
                    f"Fix tab-separated column count on {tsv_rel}:{line_no}",
                )
            )
            continue

        row_errors: list[_IssueTuple] = []
        row_id = cols[0].strip()
        if not row_id:
            row_errors.append(
                (
                    "triage-invalid",
                    f"{tsv_rel}:{line_no} has empty finding id",
                    f"Set a non-empty unique id on {tsv_rel}:{line_no}",
                )
            )
        elif row_id in seen_ids:
            row_errors.append(
                (
                    "triage-invalid",
                    f"{tsv_rel}:{line_no} duplicates finding id '{row_id}'",
                    f"Assign a unique id to {tsv_rel}:{line_no}",
                )
            )
        else:
            seen_ids.add(row_id)

        severity = _SEVERITY_MAP.get(cols[1])
        if severity is None:
            row_errors.append(
                (
                    "triage-invalid",
                    f"{tsv_rel}:{line_no} has invalid severity",
                    "Use one of HIGH, MEDIUM, or LOW",
                )
            )

        decision = _DECISION_MAP.get(cols[5])
        if decision is None:
            row_errors.append(
                (
                    "triage-invalid",
                    f"{tsv_rel}:{line_no} has invalid decision",
                    "Use one of open, fixed, deferred, or rejected",
                )
            )

        formula_cols: list[tuple[str, str]] = [
            ("id", cols[0]),
            ("source", cols[2]),
            ("location", cols[3]),
            ("summary", cols[4]),
            ("reason", cols[6]),
        ]
        if cols[8].strip() != "-":
            formula_cols.append(("commit", cols[8]))
        for col_name, col_val in formula_cols:
            if _has_formula_prefix(col_val):
                row_errors.append(
                    (
                        "triage-invalid",
                        f"{tsv_rel}:{line_no} column '{col_name}' has unescaped formula prefix",
                        "Prefix values starting with '=', '+', '-', or '@' with a leading \"'\"",
                    )
                )

        if row_errors or severity is None or decision is None:
            issues.extend(row_errors)
            continue

        evidence = tuple(
            item
            for raw_item in cols[7].split(",")
            if (item := raw_item.strip()) and item.lower() not in UNCOMMITTED_MARKERS
        )
        rows.append(
            TriageRow(
                line=line_no,
                id=row_id,
                severity=severity,
                source=cols[2],
                location=cols[3],
                summary=cols[4],
                decision=decision,
                reason=cols[6],
                evidence=evidence,
                commit=cols[8].strip(),
            )
        )

    return rows, issues, tsv_sha


def parse_findings_tsv(
    repo_root: Path,
    tsv_path: Path,
) -> tuple[list[TriageRow], list[_IssueTuple]]:
    """Parse and validate a UTF-8 LF findings.tsv file failing closed on malformed rows."""
    rows, issues, _ = _parse_findings_with_sha(repo_root, tsv_path)
    return rows, issues


def validate_debug_triage(
    repo_root: Path,
    debug_dir: Path,
    *,
    get_workspace_sha: Callable[[], str],
    get_commit_sha: Callable[[str], str],
    require_git_repo: Callable[[], None],
) -> DebugTriageResult:
    """Validate findings.tsv triage decisions, reasons, git commits, and linked evidence."""
    safe_root = ensure_within_root(repo_root, repo_root)
    safe_debug = ensure_within_root(safe_root, debug_dir)
    tsv_path = safe_debug / FINDINGS_FILENAME
    tsv_rel = _display_path(safe_root, tsv_path)
    rows, parse_issues, tsv_sha = _parse_findings_with_sha(safe_root, tsv_path)

    fixed = 0
    deferred = 0
    rejected = 0
    open_low = 0
    issues: list[_IssueTuple] = list(parse_issues)
    notes: list[_IssueTuple] = []

    for row in rows:
        if row.decision == "open":
            if row.severity in ("HIGH", "MEDIUM"):
                issues.append(
                    (
                        "triage-open",
                        f"{tsv_rel}:{row.line} finding '{row.id}' ({row.severity}) is still open",
                        "Fix with green evidence, defer, or reject with a non-empty reason",
                    )
                )
            else:
                open_low += 1
                notes.append(
                    (
                        "triage-open-low",
                        f"{tsv_rel}:{row.line} LOW finding '{row.id}' remains open",
                        "Fix, defer, or reject when prioritized",
                    )
                )
            for ev_id in row.evidence:
                _, ev_errs = verify_evidence(
                    safe_root,
                    safe_debug,
                    ev_id,
                    expected_content_sha256=None,
                )
                issues.extend(ev_errs)
        elif row.decision in ("deferred", "rejected"):
            if row.decision == "deferred":
                deferred += 1
            else:
                rejected += 1
            reason_body = row.reason.strip()
            if reason_body.startswith("'"):
                reason_body = reason_body[1:].strip()
            if not reason_body:
                issues.append(
                    (
                        "triage-missing-reason",
                        f"{tsv_rel}:{row.line} {row.decision} finding '{row.id}' lacks a reason",
                        f"Add a non-empty reason for '{row.id}' in {tsv_rel}",
                    )
                )
            for ev_id in row.evidence:
                _, ev_errs = verify_evidence(
                    safe_root,
                    safe_debug,
                    ev_id,
                    expected_content_sha256=None,
                )
                issues.extend(ev_errs)
        else:
            fixed += 1
            is_uncommitted = row.commit.lower() in UNCOMMITTED_MARKERS
            commit_valid = False
            if not is_uncommitted:
                require_git_repo()
                if commit_exists(safe_root, row.commit):
                    commit_valid = True
                else:
                    issues.append(
                        (
                            "work-missing-commit",
                            (
                                f"{tsv_rel}:{row.line} commit '{row.commit}' for '{row.id}' "
                                "not found in git"
                            ),
                            f"Update commit for '{row.id}' in {tsv_rel} to an existing commit SHA",
                        )
                    )

            if not row.evidence:
                issues.append(
                    (
                        "triage-missing-evidence",
                        f"{tsv_rel}:{row.line} fixed finding '{row.id}' has no evidence IDs",
                        "Record passing green evidence and list its ID in the evidence column",
                    )
                )
            else:
                expected_sha: str | None
                if is_uncommitted:
                    expected_sha = get_workspace_sha()
                elif commit_valid:
                    expected_sha = get_commit_sha(row.commit)
                else:
                    expected_sha = None

                row_ev_issues: list[_IssueTuple] = []
                has_valid_green = False
                for ev_id in row.evidence:
                    rec, ev_errs = verify_evidence(
                        safe_root,
                        safe_debug,
                        ev_id,
                        expected_content_sha256=expected_sha,
                    )
                    row_ev_issues.extend(ev_errs)
                    if rec is not None and rec.kind == "fail":
                        row_ev_issues.append(
                            (
                                "evidence-failed",
                                f"{tsv_rel}:{row.line} finding '{row.id}' uses fail evidence "
                                f"{rec.id}",
                                "Replace diagnostic fail evidence with passing green evidence",
                            )
                        )
                    elif rec is not None and rec.kind == "green" and not ev_errs:
                        has_valid_green = True

                if not has_valid_green and not row_ev_issues:
                    row_ev_issues.append(
                        (
                            "triage-missing-evidence",
                            f"{tsv_rel}:{row.line} fixed finding '{row.id}' lacks green evidence",
                            "Record passing green evidence and include its ID in findings.tsv",
                        )
                    )
                issues.extend(row_ev_issues)

    status: DebugTriageStatus
    if any(rule == "evidence-stale" for rule, _, _ in issues):
        status = "STALE"
    elif issues:
        status = "IN_PROGRESS"
    elif len(rows) == 0:
        status = "PENDING"
    else:
        status = "DONE"

    summary = (
        f"findings={len(rows)}, fixed={fixed}, deferred={deferred}, "
        f"rejected={rejected}, open_low={open_low}"
    )
    return DebugTriageResult(
        status=status,
        summary=summary,
        issues=tuple(issues),
        notes=tuple(notes),
        tsv_sha=tsv_sha,
    )
