"""Gate execution orchestration and evidence recording for `vibe check`."""

import time
from pathlib import Path

from vibe.cli.formatters import format_check_text
from vibe.core import (
    EVIDENCE_DIR,
    ConfigError,
    EvidenceKind,
    ExitCode,
    Finding,
    GateResult,
    ensure_within_root,
    load_config,
    resolve_work_record_dir,
    write_evidence,
)
from vibe.gates import GateStage, run_gates


def _elapsed_ms(started_at: float) -> int:
    return max(0, int((time.perf_counter() - started_at) * 1000))


def run_check(
    repo_root: Path,
    *,
    stage: GateStage = "full",
    gate: str | None = None,
    base: str | None = None,
    allow_config_change: bool = False,
    record_dir: Path | None = None,
    expect_fail: bool = False,
    commit_msg_file: Path | None = None,
) -> tuple[ExitCode, list[GateResult]]:
    """Load configuration, run requested gates, and optionally record verified evidence."""
    safe_root = ensure_within_root(repo_root, repo_root)
    if not safe_root.exists() or not safe_root.is_dir():
        raise ConfigError(
            f"Directory not found or invalid: {repo_root}",
            fix="Pass an existing repository directory with -C <dir>.",
        )

    if expect_fail and record_dir is None:
        raise ConfigError(
            "--expect-fail requires --record <work-dir>.",
            fix="Pass --record <work-dir> alongside --expect-fail.",
        )

    safe_record_dir: Path | None = None
    if record_dir is not None:
        safe_record_dir = resolve_work_record_dir(safe_root, record_dir)

    cfg = load_config(safe_root)
    exit_code, results = run_gates(
        safe_root,
        cfg,
        stage=stage,
        gate_id=gate,
        base=base,
        allow_config_change=allow_config_change,
        commit_msg_file=commit_msg_file,
    )

    if safe_record_dir is None or exit_code == ExitCode.ERROR:
        return exit_code, results

    started = time.perf_counter()
    raw_log = format_check_text(results, exit_code)

    if expect_fail:
        if exit_code == ExitCode.PASS:
            fail_finding = Finding(
                path=None,
                line=None,
                rule="expected-failure-passed",
                message=(
                    "Expected failure (--expect-fail) did not occur: check passed with exit 0"
                ),
                fix="Reproduce the failure before recording red evidence",
            )
            record_result = GateResult("record", "fail", _elapsed_ms(started), (fail_finding,))
            return ExitCode.FAIL, [*results, record_result]

        record = write_evidence(
            safe_root,
            safe_record_dir,
            kind="red",
            stage=stage,
            gate=gate,
            recorded_exit_code=int(exit_code),
            raw_log_text=raw_log,
        )
        rel_json = (
            safe_record_dir.relative_to(safe_root).as_posix()
            + f"/{EVIDENCE_DIR}/{record.id}.json"
        )
        record_result = GateResult(
            "record",
            "pass",
            _elapsed_ms(started),
            (
                Finding(
                    path=rel_json,
                    line=None,
                    rule="evidence-recorded",
                    message=f"Recorded red evidence: {record.id}",
                    fix=None,
                ),
            ),
        )
        return ExitCode.PASS, [*results, record_result]

    kind: EvidenceKind = "green" if exit_code == ExitCode.PASS else "fail"
    record = write_evidence(
        safe_root,
        safe_record_dir,
        kind=kind,
        stage=stage,
        gate=gate,
        recorded_exit_code=int(exit_code),
        raw_log_text=raw_log,
    )
    rel_json = (
        safe_record_dir.relative_to(safe_root).as_posix()
        + f"/{EVIDENCE_DIR}/{record.id}.json"
    )
    record_result = GateResult(
        "record",
        "pass",
        _elapsed_ms(started),
        (
            Finding(
                path=rel_json,
                line=None,
                rule="evidence-recorded",
                message=f"Recorded {record.kind} evidence: {record.id}",
                fix=None,
            ),
        ),
    )
    return exit_code, [*results, record_result]
