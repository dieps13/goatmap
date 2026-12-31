"""Terminal stdio setup and ASCII text/JSON output formatters."""

import io
import json
import re
import sys
from collections.abc import Sequence
from typing import cast

from baa.core import (
    CLI_NAME,
    STATUS_TAGS,
    CodebaseMapResult,
    ExitCode,
    GateResult,
    TrackItemReport,
    format_codebase_map_text,
)

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f-\x9f]+")


def _sanitize_line(text: str) -> str:
    return _CONTROL_CHARS_RE.sub(" ", text).strip()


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


def format_check_text(results: Sequence[GateResult], exit_code: ExitCode) -> str:
    """Format check or init results as concise ASCII-tagged lines plus summary."""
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
    """Serialize check or init results into a single ASCII-only JSON object."""
    status_label = {
        ExitCode.PASS: "pass",
        ExitCode.FAIL: "fail",
        ExitCode.ERROR: "error",
    }[exit_code]
    payload: dict[str, object] = {
        "schema_version": 2,
        "status": status_label,
        "exit_code": int(exit_code),
        "stage": stage,
        "checks": [result.to_dict() for result in results],
    }
    return json.dumps(payload, ensure_ascii=True)


def format_status_text(
    health: Sequence[GateResult],
    tracks: Sequence[TrackItemReport],
    repo_info: dict[str, object],
    exit_code: ExitCode,
    *,
    codebase_map: CodebaseMapResult | None = None,
) -> str:
    """Format `baa status` output with health, derived tracks, git summary, and optional map."""
    lines: list[str] = ["HEALTH:"]
    lines.append(format_check_text(health, exit_code))

    cfg_parts: list[str] = []
    raw_caps = repo_info.get("capabilities")
    if isinstance(raw_caps, list):
        caps_items = [_sanitize_line(str(item)) for item in cast(list[object], raw_caps)]
        caps_str = ",".join(caps_items) if caps_items else "none"
        cfg_parts.append(f"capabilities={caps_str}")
    lines.append(f"REPO: {' '.join(cfg_parts)}" if cfg_parts else "REPO:")
    if repo_info.get("is_git"):
        branch = _sanitize_line(str(repo_info.get("branch", "")))
        dirty = repo_info.get("dirty", 0)
        lines.append(f"  branch={branch} dirty={dirty}")
        recent_obj = repo_info.get("recent_commits")
        if isinstance(recent_obj, list):
            for commit_line in cast(list[object], recent_obj):
                lines.append(f"  commit: {_sanitize_line(str(commit_line))}")
        worktrees_obj = repo_info.get("worktrees")
        if isinstance(worktrees_obj, list):
            wt_items = cast(list[object], worktrees_obj)
            if len(wt_items) > 1:
                lines.append("  worktrees:")
                for entry in wt_items:
                    if isinstance(entry, dict):
                        wt = cast(dict[object, object], entry)
                        wt_branch = _sanitize_line(str(wt.get("branch", ""))) or "(unknown)"
                        wt_path = _sanitize_line(str(wt.get("path", "")))
                        flags = [
                            label
                            for key, label in (
                                ("current", "current"),
                                ("locked", "locked"),
                                ("prunable", "prunable"),
                            )
                            if wt.get(key) is True
                        ]
                        suffix = f" [{' '.join(flags)}]" if flags else ""
                        lines.append(f"    {wt_branch} -> {wt_path}{suffix}")
    else:
        lines.append("  not a git repository")

    lines.append("TRACKS:")
    if not tracks:
        lines.append("  (none)")
    else:
        for item in tracks:
            detail_part = f" ({_sanitize_line(item.detail)})" if item.detail else ""
            owns_part = (
                f" [owns: {', '.join(_sanitize_line(p) for p in item.owns)}]"
                if item.owns
                else ""
            )
            lines.append(
                f"  [{item.status}] {item.track}/{_sanitize_line(item.item_id)}"
                f"{detail_part}{owns_part}"
            )

    if codebase_map is not None:
        lines.append("MAP:")
        lines.append(format_codebase_map_text(codebase_map, fence=True))
    return "\n".join(lines)


def format_status_json(
    health: Sequence[GateResult],
    tracks: Sequence[TrackItemReport],
    repo_info: dict[str, object],
    exit_code: ExitCode,
    *,
    codebase_map: CodebaseMapResult | None = None,
) -> str:
    """Serialize `baa status` output into a single ASCII-only JSON object."""
    status_label = {
        ExitCode.PASS: "pass",
        ExitCode.FAIL: "fail",
        ExitCode.ERROR: "error",
    }[exit_code]
    payload: dict[str, object] = {
        "schema_version": 2,
        "status": status_label,
        "exit_code": int(exit_code),
        "stage": "status",
        "health": [result.to_dict() for result in health],
        "tracks": [item.to_dict() for item in tracks],
        "repo": repo_info,
    }
    if codebase_map is not None:
        payload["map"] = {
            "nonce": codebase_map.nonce,
            "budget_bytes": codebase_map.budget_bytes,
            "truncated": codebase_map.truncated,
            "entries": [
                {"path": entry.path, "symbols": list(entry.symbols)}
                for entry in codebase_map.entries
            ],
        }
    return json.dumps(payload, ensure_ascii=True)
