"""Environment and repository health diagnostics for `vibe doctor`."""

import os
import time
from pathlib import Path

from vibe.core import (
    CLI_NAME,
    CONFIG_FILENAME,
    MANIFEST_FILENAME,
    STATE_DIR,
    ConfigError,
    ConfigNotFoundError,
    ExitCode,
    Finding,
    GateResult,
    GitError,
    SafetyError,
    VibeConfig,
    WorkItemReport,
    check_manifest_drift,
    ensure_within_root,
    get_hooks_path,
    inspect_work_dir,
    is_git_repo,
    load_config,
    load_manifest,
    resolve_executable,
)


def _elapsed_ms(started_at: float) -> int:
    return max(0, int((time.perf_counter() - started_at) * 1000))


def _check_config(repo_root: Path) -> tuple[GateResult, VibeConfig | None]:
    started = time.perf_counter()
    try:
        cfg = load_config(repo_root)
    except ConfigNotFoundError as exc:
        finding = Finding(
            path=CONFIG_FILENAME,
            line=None,
            rule="config-missing",
            message=exc.message,
            fix=exc.fix,
        )
        return GateResult("config", "fail", _elapsed_ms(started), (finding,)), None
    except (ConfigError, SafetyError) as exc:
        active_rel = (
            CONFIG_FILENAME
            if os.path.lexists(repo_root / CONFIG_FILENAME)
            else (
                f"{STATE_DIR}/{CONFIG_FILENAME}"
                if os.path.lexists(repo_root / STATE_DIR / CONFIG_FILENAME)
                else CONFIG_FILENAME
            )
        )
        finding = Finding(
            path=active_rel,
            line=None,
            rule="config-invalid",
            message=exc.message,
            fix=exc.fix,
        )
        return GateResult("config", "error", _elapsed_ms(started), (finding,)), None
    loaded_finding = Finding(
        path=cfg.source_path,
        line=None,
        rule="config-loaded",
        message=f"loaded {cfg.source_path}",
        fix=None,
    )
    return GateResult("config", "pass", _elapsed_ms(started), (loaded_finding,)), cfg


def _check_manifest(repo_root: Path) -> GateResult:
    started = time.perf_counter()
    manifest_rel = f"{STATE_DIR}/{MANIFEST_FILENAME}"
    try:
        manifest = load_manifest(repo_root)
    except (ConfigError, SafetyError) as exc:
        finding = Finding(
            path=manifest_rel,
            line=None,
            rule="manifest-invalid",
            message=exc.message,
            fix=exc.fix,
        )
        return GateResult("manifest", "error", _elapsed_ms(started), (finding,))

    if manifest is None:
        finding = Finding(
            path=manifest_rel,
            line=None,
            rule="manifest-missing",
            message=f"{manifest_rel} not found",
            fix=f"{CLI_NAME} init",
        )
        return GateResult("manifest", "fail", _elapsed_ms(started), (finding,))

    try:
        drift = check_manifest_drift(repo_root, manifest)
    except SafetyError as exc:
        finding = Finding(
            path=manifest_rel,
            line=None,
            rule="manifest-safety",
            message=exc.message,
            fix=exc.fix,
        )
        return GateResult("manifest", "error", _elapsed_ms(started), (finding,))

    if drift:
        findings = tuple(
            Finding(
                path=rel_path,
                line=None,
                rule=f"manifest-{reason}",
                message=f"Managed file {reason}: {rel_path}",
                fix=f"{CLI_NAME} init --force",
            )
            for rel_path, reason in drift
        )
        return GateResult("manifest", "fail", _elapsed_ms(started), findings)
    return GateResult("manifest", "pass", _elapsed_ms(started))


def _check_hooks(repo_root: Path) -> GateResult:
    started = time.perf_counter()
    try:
        if not is_git_repo(repo_root):
            finding = Finding(
                path=None,
                line=None,
                rule="not-git-repo",
                message="Target directory is not inside a git repository",
                fix="git init",
            )
            return GateResult("hooks", "error", _elapsed_ms(started), (finding,))
        hooks_raw = get_hooks_path(repo_root)
    except GitError as exc:
        finding = Finding(
            path=None,
            line=None,
            rule="git-error",
            message=exc.message,
            fix=exc.fix,
        )
        return GateResult("hooks", "error", _elapsed_ms(started), (finding,))

    if hooks_raw is None:
        finding = Finding(
            path=None,
            line=None,
            rule="hooks-unset",
            message="git core.hooksPath is not configured",
            fix=f"{CLI_NAME} init --install-hooks",
        )
        return GateResult("hooks", "skip", _elapsed_ms(started), (finding,))

    raw_path = Path(hooks_raw)
    try:
        if raw_path.is_absolute():
            if raw_path.is_symlink():
                raise SafetyError(
                    f"Symlink refused for hooks path: {raw_path}",
                    fix="Use a regular directory for git core.hooksPath.",
                )
            hooks_dir = raw_path
        else:
            hooks_dir = ensure_within_root(repo_root, raw_path)
    except SafetyError as exc:
        finding = Finding(
            path=hooks_raw,
            line=None,
            rule="hooks-unsafe",
            message=exc.message,
            fix=exc.fix,
        )
        return GateResult("hooks", "error", _elapsed_ms(started), (finding,))

    if not hooks_dir.exists() or not hooks_dir.is_dir():
        finding = Finding(
            path=hooks_raw,
            line=None,
            rule="hooks-missing-dir",
            message=f"Configured core.hooksPath does not exist: {hooks_raw}",
            fix=f"{CLI_NAME} init --install-hooks",
        )
        return GateResult("hooks", "fail", _elapsed_ms(started), (finding,))
    return GateResult("hooks", "pass", _elapsed_ms(started))


def _check_tools(config: VibeConfig, repo_root: Path) -> GateResult:
    started = time.perf_counter()
    checked: set[str] = set()
    missing: list[Finding] = []
    for cmd_spec in (*config.commands.fast, *config.commands.full):
        executable = cmd_spec.cmd[0]
        if executable in checked:
            continue
        checked.add(executable)
        if resolve_executable(executable, cwd=repo_root) is None:
            missing.append(
                Finding(
                    path=None,
                    line=None,
                    rule="missing-tool",
                    message=(
                        f"Missing required executable '{executable}' "
                        f"for command '{cmd_spec.id}'"
                    ),
                    fix=f"Install '{executable}' in your active environment or PATH",
                )
            )
    if missing:
        return GateResult("tools", "error", _elapsed_ms(started), tuple(missing))
    return GateResult("tools", "pass", _elapsed_ms(started))


def run_doctor(repo_root: Path) -> tuple[ExitCode, list[GateResult]]:
    """Validate configuration, manifest integrity, git hooks, and stack executables."""
    safe_root = ensure_within_root(repo_root, repo_root)
    if not safe_root.exists() or not safe_root.is_dir():
        raise ConfigError(
            f"Directory not found or invalid: {repo_root}",
            fix="Pass an existing repository directory with -C <dir>.",
        )

    config_result, cfg = _check_config(safe_root)
    manifest_result = _check_manifest(safe_root)
    hooks_result = _check_hooks(safe_root)
    results: list[GateResult] = [config_result, manifest_result, hooks_result]
    if cfg is not None:
        results.append(_check_tools(cfg, safe_root))

    if any(result.status == "error" for result in results):
        return ExitCode.ERROR, results
    if any(result.status == "fail" for result in results):
        return ExitCode.FAIL, results
    return ExitCode.PASS, results


def run_doctor_work_reports(
    repo_root: Path,
) -> tuple[ExitCode, list[GateResult], list[WorkItemReport]]:
    """Inspect local .vibe/work items and return exit code, gate results, and raw reports."""
    started = time.perf_counter()
    safe_root = ensure_within_root(repo_root, repo_root)
    if not safe_root.exists() or not safe_root.is_dir():
        raise ConfigError(
            f"Directory not found or invalid: {repo_root}",
            fix="Pass an existing repository directory with -C <dir>.",
        )

    reports = inspect_work_dir(safe_root)
    elapsed = _elapsed_ms(started)
    if not reports:
        finding = Finding(
            path=".vibe/work",
            line=None,
            rule="work-empty",
            message="No local work items found under .vibe/work",
            fix=None,
        )
        return ExitCode.PASS, [GateResult("work", "skip", elapsed, (finding,))], []

    status_by_id = {report.work_id: report.status for report in reports}
    results: list[GateResult] = []
    for report in reports:
        if report.issues:
            findings = tuple(
                Finding(
                    path=report.plan_rel,
                    line=None,
                    rule=rule,
                    message=f"{report.status} | {msg}",
                    fix=fix,
                )
                for rule, msg, fix in report.issues
            )
            results.append(GateResult(report.work_id, "fail", 0, findings))
        elif report.status == "DONE":
            if report.track == "debug":
                done_finding = Finding(
                    path=report.plan_rel,
                    line=None,
                    rule="work-done",
                    message=f"DONE ({report.summary})",
                    fix=None,
                )
                if report.notes:
                    note_findings = tuple(
                        Finding(
                            path=report.plan_rel,
                            line=None,
                            rule=rule,
                            message=msg,
                            fix=fix,
                        )
                        for rule, msg, fix in report.notes
                    )
                    results.append(
                        GateResult(report.work_id, "skip", 0, (done_finding, *note_findings))
                    )
                else:
                    results.append(GateResult(report.work_id, "pass", 0, (done_finding,)))
            else:
                finding = Finding(
                    path=report.plan_rel,
                    line=None,
                    rule="work-done",
                    message=(
                        f"DONE (plan={report.plan_sha}, commit={report.latest_commit}, "
                        f"actor={report.latest_actor})"
                    ),
                    fix=None,
                )
                results.append(GateResult(report.work_id, "pass", 0, (finding,)))
        else:
            if report.track == "debug":
                msg = f"{report.status} ({report.summary or 'no findings.tsv'})"
            elif report.status == "BLOCKED":
                waiting = [dep for dep in report.depends_on if status_by_id.get(dep) != "DONE"]
                if waiting:
                    msg = f"BLOCKED (plan={report.plan_sha}, waiting={', '.join(waiting)})"
                else:
                    msg = f"BLOCKED (plan={report.plan_sha})"
            else:
                msg = f"{report.status} (plan={report.plan_sha})"
            finding = Finding(
                path=report.plan_rel,
                line=None,
                rule=f"work-{report.status.lower()}",
                message=msg,
                fix=None,
            )
            results.append(GateResult(report.work_id, "skip", 0, (finding,)))

    if any(result.status == "fail" for result in results):
        return ExitCode.FAIL, results, reports
    return ExitCode.PASS, results, reports


def run_doctor_work(repo_root: Path) -> tuple[ExitCode, list[GateResult]]:
    """Inspect local .vibe/work plans and derive PENDING/BLOCKED/READY/IN_PROGRESS/STALE/DONE."""
    exit_code, results, _ = run_doctor_work_reports(repo_root)
    return exit_code, results
