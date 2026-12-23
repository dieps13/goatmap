"""Gate execution orchestration and evidence recording for `vibe check`."""

import time
from pathlib import Path
from typing import cast

from vibe.cli.formatters import format_check_text
from vibe.core import (
    EVIDENCE_DIR,
    CheckStatus,
    ConfigError,
    EvidenceKind,
    ExitCode,
    Finding,
    GateResult,
    commit_exists,
    compute_verdict_key,
    ensure_within_root,
    is_git_repo,
    load_config,
    lookup_verdict,
    resolve_work_record_dir,
    store_verdict,
    write_evidence,
)
from vibe.gates import GateStage, run_gates


def _elapsed_ms(started_at: float) -> int:
    return max(0, int((time.perf_counter() - started_at) * 1000))


def _is_strict_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _deserialize_cached_gates(
    raw_gates: tuple[dict[str, object], ...],
) -> list[GateResult] | None:
    rebuilt: list[GateResult] = []
    for raw in raw_gates:
        gate_id_obj = raw.get("id")
        status_raw = raw.get("status")
        duration_ms_obj = raw.get("duration_ms")
        raw_findings = raw.get("findings")
        if (
            not isinstance(gate_id_obj, str)
            or not gate_id_obj
            or status_raw not in ("pass", "skip")
            or not _is_strict_int(duration_ms_obj)
            or not isinstance(duration_ms_obj, int)
            or duration_ms_obj < 0
            or not isinstance(raw_findings, list)
        ):
            return None
        status: CheckStatus = "skip" if status_raw == "skip" else "pass"
        findings_list: list[Finding] = []
        for entry in cast(list[object], raw_findings):
            if not isinstance(entry, dict):
                return None
            raw_entry = cast(dict[object, object], entry)
            if not all(isinstance(k, str) for k in raw_entry):
                return None
            entry_map = cast(dict[str, object], raw_entry)
            path_val = entry_map.get("path")
            line_val = entry_map.get("line")
            rule_val = entry_map.get("rule")
            message_val = entry_map.get("message")
            fix_val = entry_map.get("fix")
            if (
                (path_val is not None and not isinstance(path_val, str))
                or (
                    line_val is not None
                    and (
                        not _is_strict_int(line_val)
                        or not isinstance(line_val, int)
                        or line_val < 1
                    )
                )
                or not isinstance(rule_val, str)
                or not isinstance(message_val, str)
                or (fix_val is not None and not isinstance(fix_val, str))
            ):
                return None
            findings_list.append(
                Finding(
                    path=path_val,
                    line=line_val,
                    rule=rule_val,
                    message=message_val,
                    fix=fix_val,
                )
            )
        rebuilt.append(GateResult(gate_id_obj, status, duration_ms_obj, tuple(findings_list)))
    return rebuilt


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
    parallel: bool = False,
    reuse_verdict: bool = False,
) -> tuple[ExitCode, list[GateResult]]:
    """Load configuration, run requested gates, and optionally record or reuse verdicts."""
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
    if reuse_verdict and (record_dir is not None or expect_fail):
        raise ConfigError(
            "--reuse-verdict cannot be combined with --record or --expect-fail.",
            fix="Run checks fresh when recording evidence.",
        )
    if reuse_verdict and gate is not None:
        raise ConfigError(
            "--reuse-verdict applies to stage runs, not --gate.",
            fix="Remove --gate or omit --reuse-verdict.",
        )
    if reuse_verdict and (allow_config_change or parallel or commit_msg_file is not None):
        raise ConfigError(
            "--reuse-verdict cannot be combined with --allow-config-change, "
            "--parallel, or --commit-msg-file.",
            fix="Run checks fresh when passing those flags.",
        )

    safe_record_dir: Path | None = None
    if record_dir is not None:
        safe_record_dir = resolve_work_record_dir(safe_root, record_dir)

    cfg = load_config(safe_root)
    verdict_key = None
    cache_base: str | None = None
    can_use_cache = reuse_verdict and "worktree-guard" not in cfg.gates.enabled
    if can_use_cache:
        if base is not None:
            cache_base = base
        elif not is_git_repo(safe_root):
            cache_base = "HEAD"
        elif commit_exists(safe_root, "HEAD~1"):
            cache_base = "HEAD~1"
        else:
            cache_base = None
        if cache_base is not None:
            candidate_key = compute_verdict_key(safe_root, cfg, stage=stage, base_ref=cache_base)
            if candidate_key is not None and candidate_key.patch_id != "empty":
                verdict_key = candidate_key
                cached = lookup_verdict(safe_root, verdict_key)
                if cached is not None:
                    reused_results = _deserialize_cached_gates(cached.gates)
                    if reused_results is not None:
                        reused_results.append(
                            GateResult(
                                "verdict-cache",
                                "pass",
                                0,
                                (
                                    Finding(
                                        path=None,
                                        line=None,
                                        rule="verdict-reused",
                                        message=(
                                            f"Reused cached passing verdict "
                                            f"({verdict_key.patch_id[:12]})"
                                        ),
                                        fix=None,
                                    ),
                                ),
                            )
                        )
                        return ExitCode.PASS, reused_results

    exit_code, results = run_gates(
        safe_root,
        cfg,
        stage=stage,
        gate_id=gate,
        base=base,
        allow_config_change=allow_config_change,
        commit_msg_file=commit_msg_file,
        parallel=parallel,
    )

    if (
        can_use_cache
        and cache_base is not None
        and verdict_key is not None
        and exit_code == ExitCode.PASS
    ):
        post_key = compute_verdict_key(safe_root, cfg, stage=stage, base_ref=cache_base)
        if post_key == verdict_key:
            store_verdict(safe_root, verdict_key, exit_code=0, results=results)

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
