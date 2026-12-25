"""Strict whitelist guard and safe TTL cleanup for CLI-owned goat/tmp/."""

import os
import time
from pathlib import Path

from goatmap.core import (
    TMP_DIR_REL_PATH,
    Finding,
    GateResult,
    GoatMapConfig,
    SafetyError,
    ensure_within_root,
)

_CHECK_ID = "tmp-guard"
_ALLOWED_SUBDIRS: dict[str, str] = {
    "logs": ".log",
    "cache": ".json",
}
_SECONDS_PER_DAY = 86_400.0
_FOREIGN_FIX = (
    "Move important files to goat/docs/rfcs/open/ or goat/works/, or remove this entry."
)


def _elapsed_ms(started: float) -> int:
    return max(0, int((time.perf_counter() - started) * 1000))


def _record_foreign(rel: str, findings: list[Finding]) -> None:
    findings.append(
        Finding(
            path=rel,
            line=None,
            rule="tmp-foreign-file",
            message="Unmanaged file or directory inside goat/tmp/",
            fix=_FOREIGN_FIX,
        )
    )


def _scan_bucket(
    safe_root: Path,
    bucket_dir: Path,
    required_suffix: str,
    *,
    cutoff: float | None,
    findings: list[Finding],
) -> None:
    for entry in sorted(bucket_dir.iterdir(), key=lambda path: path.name):
        checked = ensure_within_root(safe_root, entry)
        rel = checked.relative_to(safe_root).as_posix()
        if checked.is_dir() or not checked.is_file():
            _record_foreign(rel, findings)
            continue
        if not checked.name.lower().endswith(required_suffix):
            _record_foreign(rel, findings)
            continue
        try:
            stat_result = os.lstat(checked)
        except OSError as exc:
            raise SafetyError(
                f"Cannot inspect {rel}: {exc}",
                fix="Check permissions on goat/tmp/ and retry.",
            ) from exc
        if stat_result.st_nlink > 1:
            _record_foreign(rel, findings)
            continue
        if cutoff is not None and stat_result.st_mtime < cutoff:
            try:
                checked.unlink()
            except OSError as exc:
                raise SafetyError(
                    f"Cannot prune expired temp file {rel}: {exc}",
                    fix="Close processes using the file and retry.",
                ) from exc


def run_tmp_guard(
    repo_root: Path,
    config: GoatMapConfig,
    *,
    prune: bool = True,
) -> GateResult:
    """Enforce logs/*.log and cache/*.json whitelist in goat/tmp/ and prune only expired entries."""
    started = time.perf_counter()
    findings: list[Finding] = []
    try:
        safe_root = ensure_within_root(repo_root, repo_root)
        tmp_dir = ensure_within_root(safe_root, safe_root / TMP_DIR_REL_PATH)
        if not tmp_dir.exists():
            return GateResult(_CHECK_ID, "pass", _elapsed_ms(started))
        if not tmp_dir.is_dir():
            return GateResult(
                _CHECK_ID,
                "error",
                _elapsed_ms(started),
                (
                    Finding(
                        path=TMP_DIR_REL_PATH,
                        line=None,
                        rule="tmp-guard-error",
                        message=f"{TMP_DIR_REL_PATH} is not a directory.",
                        fix=f"Replace {TMP_DIR_REL_PATH} with a regular directory.",
                    ),
                ),
            )

        cutoff: float | None = None
        if prune and config.tmp.ttl_days > 0:
            cutoff = time.time() - (config.tmp.ttl_days * _SECONDS_PER_DAY)

        for entry in sorted(tmp_dir.iterdir(), key=lambda path: path.name):
            checked = ensure_within_root(safe_root, entry)
            rel = checked.relative_to(safe_root).as_posix()
            required_suffix = _ALLOWED_SUBDIRS.get(checked.name)
            if required_suffix is None or not checked.is_dir():
                _record_foreign(rel, findings)
                continue
            _scan_bucket(
                safe_root,
                checked,
                required_suffix,
                cutoff=cutoff,
                findings=findings,
            )
    except SafetyError as exc:
        return GateResult(
            _CHECK_ID,
            "error",
            _elapsed_ms(started),
            (
                Finding(
                    path=None,
                    line=None,
                    rule="tmp-guard-error",
                    message=exc.message,
                    fix=exc.fix,
                ),
            ),
        )

    status = "fail" if findings else "pass"
    return GateResult(_CHECK_ID, status, _elapsed_ms(started), tuple(findings))
