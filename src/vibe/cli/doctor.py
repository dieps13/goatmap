"""Environment and repository health diagnostics for `vibe doctor`."""

import os
import stat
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
    append_remediation_report,
    build_review_package,
    check_manifest_drift,
    detect_worktree_state,
    ensure_within_root,
    evaluate_worktree_guard,
    get_hooks_path,
    inspect_work_dir,
    is_git_repo,
    list_worktrees,
    load_config,
    load_manifest,
    read_text_utf8,
    resolve_executable,
    run_convergence_audit,
    run_git,
)

_HOOK_LF_TARGETS: tuple[str, ...] = (".githooks/pre-commit", ".githooks/commit-msg")
_DISALLOWED_REPARSE_TAGS = frozenset({
    0xA0000003,  # IO_REPARSE_TAG_MOUNT_POINT (junction)
    0xA000000C,  # IO_REPARSE_TAG_SYMLINK
    0xA000001D,  # IO_REPARSE_TAG_LX_SYMLINK (WSL symlink)
})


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


def _validate_regular_file(repo_root: Path, rel_path: str) -> Path | None:
    safe_path = ensure_within_root(repo_root, Path(rel_path))
    try:
        stat_result = os.lstat(safe_path)
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise SafetyError(
            f"Cannot inspect path metadata for {rel_path}: {exc}",
            fix="Check file permissions and remove inaccessible links.",
        ) from exc

    reparse_tag: object = getattr(stat_result, "st_reparse_tag", 0)
    if stat.S_ISLNK(stat_result.st_mode) or (
        isinstance(reparse_tag, int) and reparse_tag in _DISALLOWED_REPARSE_TAGS
    ):
        raise SafetyError(
            f"Symlink or junction refused: {rel_path}",
            fix="Replace symlinks or directory junctions with regular files.",
        )
    if not stat.S_ISREG(stat_result.st_mode):
        raise SafetyError(
            f"Non-regular file refused: {rel_path}",
            fix="Replace with a regular file.",
        )
    if stat_result.st_nlink > 1:
        raise SafetyError(
            f"Hardlink refused: {rel_path}",
            fix="Replace hardlinked files with independent regular files.",
        )
    return safe_path


def _read_hook_bytes_bounded(safe_path: Path, rel_path: str) -> bytes:
    max_hook_bytes = 2 * 1024 * 1024
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    try:
        fd = os.open(safe_path, flags)
    except OSError as exc:
        raise SafetyError(
            f"Cannot open {rel_path}: {exc}",
            fix="Verify file permissions and remove symlinks.",
        ) from exc
    try:
        st = os.fstat(fd)
        reparse_tag: object = getattr(st, "st_reparse_tag", 0)
        if stat.S_ISLNK(st.st_mode) or (
            isinstance(reparse_tag, int) and reparse_tag in _DISALLOWED_REPARSE_TAGS
        ):
            raise SafetyError(
                f"Symlink or junction refused: {rel_path}",
                fix="Replace symlinks or directory junctions with regular files.",
            )
        if not stat.S_ISREG(st.st_mode):
            raise SafetyError(
                f"Non-regular file refused: {rel_path}",
                fix="Replace with a regular file.",
            )
        if st.st_nlink > 1:
            raise SafetyError(
                f"Hardlink refused: {rel_path}",
                fix="Replace hardlinked files with independent regular files.",
            )
        if st.st_size > max_hook_bytes:
            raise SafetyError(
                f"Hook file exceeds {max_hook_bytes}-byte limit: {rel_path}",
                fix="Keep git hook scripts under 2 MB.",
            )
        chunks: list[bytes] = []
        total = 0
        while total <= max_hook_bytes:
            chunk = os.read(fd, min(65536, max_hook_bytes + 1 - total))
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
    finally:
        os.close(fd)
    if total > max_hook_bytes:
        raise SafetyError(
            f"Hook file exceeds {max_hook_bytes}-byte limit: {rel_path}",
            fix="Keep git hook scripts under 2 MB.",
        )
    return b"".join(chunks)


def _gitattributes_pins_lf(text: str, *, has_commit_msg: bool) -> bool:
    pins_pre_commit = False
    pins_commit_msg = False
    pins_vibe = False
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        pattern = parts[0].strip('"')
        attrs = [tok.lower() for tok in parts[1:]]
        sets_lf: bool | None = None
        for attr in attrs:
            if attr == "eol=lf":
                sets_lf = True
            elif attr in {"eol=crlf", "eol=native", "!eol", "-eol", "-text", "binary"}:
                sets_lf = False
        if sets_lf is None:
            continue
        if pattern == "*":
            pins_pre_commit = sets_lf
            pins_commit_msg = sets_lf
            pins_vibe = sets_lf
        elif pattern in {".githooks/*", ".githooks/**"}:
            pins_pre_commit = sets_lf
            pins_commit_msg = sets_lf
        elif pattern == ".githooks/pre-commit":
            pins_pre_commit = sets_lf
        elif pattern == ".githooks/commit-msg":
            pins_commit_msg = sets_lf
        elif pattern in {".vibe/*", ".vibe/**"}:
            pins_vibe = sets_lf
    return pins_vibe and pins_pre_commit and (pins_commit_msg or not has_commit_msg)


def _check_line_endings(repo_root: Path) -> GateResult:
    started = time.perf_counter()
    crlf_findings: list[Finding] = []
    for rel in _HOOK_LF_TARGETS:
        try:
            safe_path = _validate_regular_file(repo_root, rel)
            if safe_path is None:
                continue
            raw = _read_hook_bytes_bounded(safe_path, rel)
        except SafetyError as exc:
            finding = Finding(
                path=rel,
                line=None,
                rule="line-endings-safety",
                message=exc.message,
                fix=exc.fix,
            )
            return GateResult("line-endings", "error", _elapsed_ms(started), (finding,))
        except OSError as exc:
            finding = Finding(
                path=rel,
                line=None,
                rule="line-endings-safety",
                message=f"Cannot read {rel}: {exc}",
                fix="Verify file permissions and retry.",
            )
            return GateResult("line-endings", "error", _elapsed_ms(started), (finding,))
        if b"\r\n" in raw:
            crlf_findings.append(
                Finding(
                    path=rel,
                    line=None,
                    rule="hook-crlf",
                    message=f"CRLF line endings detected in {rel}",
                    fix=(
                        "Convert hook to LF and pin '.githooks/* text eol=lf' "
                        "in .gitattributes"
                    ),
                )
            )

    if crlf_findings:
        return GateResult("line-endings", "fail", _elapsed_ms(started), tuple(crlf_findings))

    try:
        in_git = is_git_repo(repo_root)
        if in_git:
            proc = run_git(repo_root, ["config", "--get", "core.autocrlf"])
        else:
            proc = None
    except GitError as exc:
        finding = Finding(
            path=None,
            line=None,
            rule="git-error",
            message=exc.message,
            fix=exc.fix,
        )
        return GateResult("line-endings", "error", _elapsed_ms(started), (finding,))

    if proc is not None:
        if proc.returncode not in (0, 1) or (proc.returncode == 1 and proc.stderr.strip()):
            detail = proc.stderr.strip() or f"exit code {proc.returncode}"
            finding = Finding(
                path=None,
                line=None,
                rule="git-error",
                message=f"Failed to read git core.autocrlf: {detail}",
                fix="Verify git configuration inside the repository.",
            )
            return GateResult("line-endings", "error", _elapsed_ms(started), (finding,))
        if proc.returncode == 0 and proc.stdout.strip().lower() == "true":
            pinned = False
            try:
                attrs_path = _validate_regular_file(repo_root, ".gitattributes")
                if attrs_path is not None:
                    attrs_text = read_text_utf8(
                        attrs_path,
                        root=repo_root,
                        allow_bom=True,
                        refuse_hardlink=True,
                    )
                    has_commit_msg = os.path.lexists(repo_root / ".githooks" / "commit-msg")
                    pinned = _gitattributes_pins_lf(attrs_text, has_commit_msg=has_commit_msg)
            except SafetyError as exc:
                finding = Finding(
                    path=".gitattributes",
                    line=None,
                    rule="line-endings-safety",
                    message=exc.message,
                    fix=exc.fix,
                )
                return GateResult("line-endings", "error", _elapsed_ms(started), (finding,))
            if not pinned:
                finding = Finding(
                    path=".gitattributes",
                    line=None,
                    rule="autocrlf-lf-advisory",
                    message="git core.autocrlf=true without LF pinning in .gitattributes",
                    fix=(
                        "Add '.githooks/* text eol=lf' and '.vibe/* text eol=lf' "
                        "to .gitattributes"
                    ),
                )
                return GateResult("line-endings", "skip", _elapsed_ms(started), (finding,))

    return GateResult("line-endings", "pass", _elapsed_ms(started))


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
    """Validate config, manifest integrity, git hooks, line endings, and stack executables."""
    safe_root = ensure_within_root(repo_root, repo_root)
    if not safe_root.exists() or not safe_root.is_dir():
        raise ConfigError(
            f"Directory not found or invalid: {repo_root}",
            fix="Pass an existing repository directory with -C <dir>.",
        )

    config_result, cfg = _check_config(safe_root)
    manifest_result = _check_manifest(safe_root)
    hooks_result = _check_hooks(safe_root)
    line_endings_result = _check_line_endings(safe_root)
    results: list[GateResult] = [
        config_result,
        manifest_result,
        hooks_result,
        line_endings_result,
    ]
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


def run_doctor_worktree(
    repo_root: Path,
    *,
    parallel: bool = False,
    review_base: str | None = None,
) -> tuple[ExitCode, list[GateResult]]:
    """Inspect worktree state, conditional guard, porcelain list, and optional review package."""
    safe_root = ensure_within_root(repo_root, repo_root)
    if not safe_root.exists() or not safe_root.is_dir():
        raise ConfigError(
            f"Directory not found or invalid: {repo_root}",
            fix="Pass an existing repository directory with -C <dir>.",
        )

    results: list[GateResult] = []
    started = time.perf_counter()
    try:
        state = detect_worktree_state(safe_root)
    except (GitError, SafetyError, ConfigError) as exc:
        finding = Finding(
            path=None,
            line=None,
            rule="worktree-state-error",
            message=exc.message,
            fix=exc.fix,
        )
        return (
            ExitCode.ERROR,
            [GateResult("worktree-state", "error", _elapsed_ms(started), (finding,))],
        )

    branch_label = state.branch if state.branch is not None else "detached"
    state_finding = Finding(
        path=None,
        line=None,
        rule="worktree-state",
        message=(
            f"linked={state.is_linked_worktree}, submodule={state.is_submodule}, "
            f"branch={branch_label}, dirty={state.dirty_count}"
        ),
        fix=None,
    )
    results.append(GateResult("worktree-state", "pass", _elapsed_ms(started), (state_finding,)))

    started_guard = time.perf_counter()
    try:
        reports = inspect_work_dir(safe_root)
        active_count = sum(1 for item in reports if item.status in {"READY", "IN_PROGRESS"})
        guard_findings = evaluate_worktree_guard(
            safe_root,
            parallel=parallel,
            active_work_items=active_count,
        )
        guard_status = "fail" if guard_findings else "pass"
        results.append(
            GateResult(
                "worktree-guard",
                guard_status,
                _elapsed_ms(started_guard),
                tuple(guard_findings),
            )
        )
    except (GitError, SafetyError, ConfigError) as exc:
        results.append(
            GateResult(
                "worktree-guard",
                "error",
                _elapsed_ms(started_guard),
                (
                    Finding(
                        path=None,
                        line=None,
                        rule="worktree-guard-error",
                        message=exc.message,
                        fix=exc.fix,
                    ),
                ),
            )
        )

    started_list = time.perf_counter()
    try:
        entries = list_worktrees(safe_root, base_ref=review_base)
        entry_findings = tuple(
            Finding(
                path=None,
                line=None,
                rule=f"worktree-{entry.kind}",
                message=(
                    f"kind={entry.kind}, branch={entry.branch or 'detached'}, "
                    f"dirty={entry.is_dirty}, merged={entry.is_merged}, path={entry.path}"
                ),
                fix=None,
            )
            for entry in entries
        )
        results.append(GateResult("worktrees", "pass", _elapsed_ms(started_list), entry_findings))
    except (GitError, SafetyError, ConfigError) as exc:
        results.append(
            GateResult(
                "worktrees",
                "error",
                _elapsed_ms(started_list),
                (
                    Finding(
                        path=None,
                        line=None,
                        rule="worktrees-error",
                        message=exc.message,
                        fix=exc.fix,
                    ),
                ),
            )
        )

    if review_base is not None:
        started_pkg = time.perf_counter()
        try:
            pkg = build_review_package(safe_root, review_base)
            pkg_findings = [
                Finding(
                    path=None,
                    line=None,
                    rule="review-package",
                    message=(
                        f"{pkg.base_ref}..{pkg.head_sha[:12]} "
                        f"(commits={pkg.commit_count}, ahead={pkg.ahead}, "
                        f"behind={pkg.behind}, files={len(pkg.changed_files)})"
                    ),
                    fix=None,
                )
            ]
            for rel_file in pkg.changed_files:
                pkg_findings.append(
                    Finding(
                        path=rel_file,
                        line=None,
                        rule="review-file",
                        message=f"changed: {rel_file}",
                        fix=None,
                    )
                )
            for stat_line in pkg.diff_stat.splitlines():
                cleaned_stat = stat_line.strip()
                if cleaned_stat:
                    pkg_findings.append(
                        Finding(
                            path=None,
                            line=None,
                            rule="review-diff-stat",
                            message=cleaned_stat,
                            fix=None,
                        )
                    )
            results.append(
                GateResult(
                    "review-package",
                    "pass",
                    _elapsed_ms(started_pkg),
                    tuple(pkg_findings),
                )
            )
        except (GitError, SafetyError, ConfigError) as exc:
            results.append(
                GateResult(
                    "review-package",
                    "error",
                    _elapsed_ms(started_pkg),
                    (
                        Finding(
                            path=None,
                            line=None,
                            rule="review-package-error",
                            message=exc.message,
                            fix=exc.fix,
                        ),
                    ),
                )
            )

    if any(result.status == "error" for result in results):
        return ExitCode.ERROR, results
    if any(result.status == "fail" for result in results):
        return ExitCode.FAIL, results
    return ExitCode.PASS, results


def run_doctor_converge(
    repo_root: Path,
    *,
    spec_path: Path,
    plan_path: Path | None = None,
    base_ref: str | None = None,
    append_to: Path | None = None,
) -> tuple[ExitCode, list[GateResult]]:
    """Run read-only convergence audit and optional append-only remediation under .vibe/work/."""
    started = time.perf_counter()
    safe_root = ensure_within_root(repo_root, repo_root)
    if not safe_root.exists() or not safe_root.is_dir():
        raise ConfigError(
            f"Directory not found or invalid: {repo_root}",
            fix="Pass an existing repository directory with -C <dir>.",
        )

    report = run_convergence_audit(
        safe_root,
        spec_path,
        plan_path=plan_path,
        base_ref=base_ref,
    )
    safe_append: Path | None = None
    appended = False
    if append_to is not None:
        safe_append = ensure_within_root(safe_root, append_to)
        appended = append_remediation_report(safe_root, safe_append, report)

    elapsed = _elapsed_ms(started)
    if report.converged:
        finding = Finding(
            path=report.spec_rel,
            line=None,
            rule="converged",
            message=f"Converged ({report.spec_rel}): 0 gaps",
            fix=None,
        )
        return ExitCode.PASS, [GateResult("converge", "pass", elapsed, (finding,))]

    gap_findings = tuple(
        Finding(
            path=gap.path,
            line=None,
            rule=f"converge-{gap.category}",
            message=f"[{gap.category}] {gap.message}",
            fix=gap.fix,
        )
        for gap in report.gaps
    )
    results: list[GateResult] = [GateResult("converge", "fail", elapsed, gap_findings)]
    if safe_append is not None and appended:
        rel_target = os.path.relpath(str(safe_append), str(safe_root)).replace("\\", "/")
        results.append(
            GateResult(
                "remediation",
                "pass",
                0,
                (
                    Finding(
                        path=rel_target,
                        line=None,
                        rule="remediation-appended",
                        message=f"Appended {len(report.gaps)} gap(s) to {rel_target}",
                        fix=None,
                    ),
                ),
            )
        )
    return ExitCode.FAIL, results
