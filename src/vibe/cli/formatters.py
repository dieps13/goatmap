"""Terminal stdio setup and text/JSON output formatters."""

import io
import json
import sys
from collections.abc import Sequence

from vibe.core import CLI_NAME, STATUS_TAGS, ExitCode, GateResult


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
    parts = [f"{STATUS_TAGS['error']} {message}"]
    if fix:
        parts.append(f"fix: {fix}")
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
                suffix = f" | fix: {finding.fix}" if finding.fix else ""
                lines.append(f"{tag} {result.id}: {finding.message}{suffix}")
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
                    location = (
                        f" {finding.path}:{finding.line}"
                        if finding.line is not None
                        else f" {finding.path}"
                    )
                suffix = f" | fix: {finding.fix}" if finding.fix else ""
                lines.append(
                    f"{tag} {result.id}{location} | {finding.rule} ({finding.message}){suffix}"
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
