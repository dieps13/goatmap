"""Terminal stdio setup and text/JSON output formatters."""

import io
import json
import re
import sys
from collections.abc import Sequence

from vibe.core import CLI_NAME, STATUS_TAGS, ExitCode, GateResult

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f-\x9f]+")
_NON_ALNUM_RE = re.compile(r"[^A-Za-z0-9]+")
_MERMAID_RESERVED_IDS = frozenset({
    "class",
    "classdef",
    "click",
    "default",
    "direction",
    "end",
    "flowchart",
    "graph",
    "linkstyle",
    "style",
    "subgraph",
})


def _sanitize_line(text: str) -> str:
    return _CONTROL_CHARS_RE.sub(" ", text).strip()


def _sanitize_mermaid_label(text: str) -> str:
    cleaned = (
        _sanitize_line(text)
        .replace("#", "#35;")
        .replace('"', "'")
        .replace("<", "")
        .replace(">", "")
        .replace("`", "")
        .replace("[", "")
        .replace("]", "")
    )
    return cleaned.encode("ascii", "replace").decode("ascii")


def configure_stdio() -> None:
    """Reconfigure standard output and error streams to UTF-8 with replacement."""
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass


def format_error_text(message: str, *, fix: str | None = None) -> str:
    """Format a concise ASCII-tagged error line without stack traces."""
    parts = [f"{STATUS_TAGS['error']} {_sanitize_line(message)}"]
    if fix:
        parts.append(f"fix: {_sanitize_line(fix)}")
    parts.append(f"run '{CLI_NAME} --help'")
    return " | ".join(parts)


def format_doctor_text(results: Sequence[GateResult], exit_code: ExitCode) -> str:
    """Format doctor results as deterministic ASCII-tagged lines plus summary."""
    lines: list[str] = []
    for result in results:
        tag = STATUS_TAGS[result.status]
        if result.status == "pass" and not result.findings:
            lines.append(f"{tag} {result.id} (0 issues, {result.duration_ms / 1000:.2f}s)")
            continue
        if result.findings:
            for finding in result.findings:
                suffix = f" | fix: {_sanitize_line(finding.fix)}" if finding.fix else ""
                lines.append(f"{tag} {result.id}: {_sanitize_line(finding.message)}{suffix}")
        else:
            lines.append(f"{tag} {result.id}")

    passed = sum(1 for item in results if item.status == "pass")
    failed = sum(1 for item in results if item.status == "fail")
    errors = sum(1 for item in results if item.status == "error")
    status_label = {
        ExitCode.PASS: "PASS",
        ExitCode.FAIL: "FAIL",
        ExitCode.ERROR: "ERROR",
    }[exit_code]
    lines.append(f"SUMMARY: {status_label} ({passed} passed, {failed} failed, {errors} errors)")
    return "\n".join(lines)


def format_check_text(results: Sequence[GateResult], exit_code: ExitCode) -> str:
    """Format gate check results as concise ASCII-tagged lines plus summary."""
    lines: list[str] = []
    for result in results:
        tag = STATUS_TAGS[result.status]
        if result.status == "pass" and not result.findings:
            lines.append(f"{tag} {result.id} (0 issues, {result.duration_ms / 1000:.2f}s)")
            continue
        if result.findings:
            for finding in result.findings:
                location = ""
                if finding.path is not None:
                    safe_path = _sanitize_line(finding.path)
                    location = (
                        f" {safe_path}:{finding.line}"
                        if finding.line is not None
                        else f" {safe_path}"
                    )
                suffix = f" | fix: {_sanitize_line(finding.fix)}" if finding.fix else ""
                safe_rule = _sanitize_line(finding.rule)
                safe_msg = _sanitize_line(finding.message)
                lines.append(
                    f"{tag} {result.id}{location} | {safe_rule} ({safe_msg}){suffix}"
                )
        else:
            lines.append(f"{tag} {result.id}")

    passed = sum(1 for item in results if item.status == "pass")
    failed = sum(1 for item in results if item.status == "fail")
    errors = sum(1 for item in results if item.status == "error")
    status_label = {
        ExitCode.PASS: "PASS",
        ExitCode.FAIL: "FAIL",
        ExitCode.ERROR: "ERROR",
    }[exit_code]
    lines.append(f"SUMMARY: {status_label} ({passed} passed, {failed} failed, {errors} errors)")
    return "\n".join(lines)


def format_json_report(
    stage: str,
    results: Sequence[GateResult],
    exit_code: ExitCode,
) -> str:
    """Serialize results into a single ASCII-only JSON object."""
    status_label = {
        ExitCode.PASS: "pass",
        ExitCode.FAIL: "fail",
        ExitCode.ERROR: "error",
    }[exit_code]
    payload: dict[str, object] = {
        "schema_version": 1,
        "status": status_label,
        "exit_code": int(exit_code),
        "stage": stage,
        "gates": [result.to_dict() for result in results],
    }
    return json.dumps(payload, ensure_ascii=True)


def format_work_mermaid(items: Sequence[tuple[str, str, Sequence[str]]]) -> str:
    """Format local work items and dependencies as an ASCII Mermaid flowchart."""
    if not items:
        return 'flowchart LR\n  empty["No local work items"]'

    sorted_items = sorted(items, key=lambda item: item[0])
    used_ids: set[str] = set()
    node_ids: dict[str, str] = {}
    lines = ["flowchart LR"]

    for work_id, status, _depends_on in sorted_items:
        cleaned_id = _NON_ALNUM_RE.sub("_", work_id).strip("_")
        candidate = (
            f"n_{cleaned_id}"
            if (
                not cleaned_id
                or cleaned_id[0].isdigit()
                or cleaned_id.lower() in _MERMAID_RESERVED_IDS
            )
            else cleaned_id
        )
        node_id = candidate
        suffix = 2
        while node_id in used_ids:
            node_id = f"{candidate}_{suffix}"
            suffix += 1
        used_ids.add(node_id)
        node_ids[work_id] = node_id

        safe_work_id = _sanitize_mermaid_label(work_id)
        safe_status = _sanitize_mermaid_label(status)
        lines.append(f'  {node_id}["{safe_work_id} ({safe_status})"]')

    for work_id, _status, depends_on in sorted_items:
        target = node_ids[work_id]
        for dep in sorted(set(depends_on)):
            source = node_ids.get(dep)
            if source is not None:
                lines.append(f"  {source} --> {target}")

    return "\n".join(lines)
