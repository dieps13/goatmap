"""Repository scaffolding for `baa init` (default and --local modes)."""

import os
import time
from pathlib import Path

from goatmap.assets import get_init_plan, render_template
from goatmap.core import (
    CLI_NAME,
    FENCE_START,
    GOAT_DIR,
    ConfigError,
    ControlMode,
    ExitCode,
    Finding,
    GateResult,
    GitError,
    ProfileName,
    ReviewerKind,
    SafetyError,
    atomic_write_text,
    default_reviewer_for_mode,
    elapsed_ms,
    ensure_within_root,
    get_hooks_path,
    is_git_repo,
    read_text_utf8,
    refuse_reparse_chain,
    resolve_git_path,
    set_hooks_path,
    update_fenced_block,
)

_PRE_COMMIT_REL_PATH = ".githooks/pre-commit"


def _prepare_local_exclude(safe_root: Path) -> tuple[Path, str | None]:
    """Validate git info/exclude and return (path, updated_content or None if already set)."""
    exclude_path = resolve_git_path(safe_root, "info/exclude")
    refuse_reparse_chain(exclude_path, stop_at=exclude_path.parent.parent)
    if exclude_path.exists() and not exclude_path.is_file():
        raise SafetyError(
            f"Expected regular file but found non-file: {exclude_path}",
            fix="Replace git info/exclude with a regular file.",
        )
    existing = (
        read_text_utf8(exclude_path, root=None, allow_bom=True, refuse_hardlink=True)
        if exclude_path.exists()
        else ""
    )
    entry = f"{GOAT_DIR}/"
    if any(line.rstrip(" \t") in {entry, GOAT_DIR} for line in existing.splitlines()):
        return exclude_path, None
    normalized = existing.replace("\r\n", "\n")
    sep = "" if (not normalized or normalized.endswith("\n")) else "\n"
    return exclude_path, f"{normalized}{sep}{entry}\n"


def _configure_hooks(
    safe_root: Path,
    *,
    local: bool,
    hooks: bool,
    dry_run: bool,
    force: bool,
) -> GateResult:
    started = time.perf_counter()
    if local:
        return GateResult(
            "hooks",
            "skip",
            elapsed_ms(started),
            (
                Finding(
                    path=None,
                    line=None,
                    rule="hooks-local-manual",
                    message="Local mode left git hooks untouched",
                    fix=f"Add '{CLI_NAME} check --fast' to your existing pre-commit hook",
                ),
            ),
        )
    if not hooks:
        return GateResult(
            "hooks",
            "skip",
            elapsed_ms(started),
            (
                Finding(
                    path=None,
                    line=None,
                    rule="hooks-opt-in",
                    message="Git pre-commit hooks not enabled (opt-in)",
                    fix=f"Re-run '{CLI_NAME} init --hooks' if you want a local pre-commit hook",
                ),
            ),
        )
    if not is_git_repo(safe_root):
        return GateResult(
            "hooks",
            "skip",
            elapsed_ms(started),
            (
                Finding(
                    path=None,
                    line=None,
                    rule="hooks-not-git",
                    message=(
                        "Not a git repository; hooks not installed and 'baa check' requires git"
                    ),
                    fix=f"Run 'git init -b main' then '{CLI_NAME} init'",
                ),
            ),
        )

    existing_hooks_path = get_hooks_path(safe_root)
    normalized_hooks_path = (
        existing_hooks_path.replace("\\", "/").removeprefix("./").rstrip("/")
        if existing_hooks_path is not None
        else None
    )
    if normalized_hooks_path == ".githooks":
        return GateResult("hooks", "pass", elapsed_ms(started))

    default_hook_path = resolve_git_path(safe_root, "hooks/pre-commit")
    has_hooks_path_conflict = normalized_hooks_path is not None
    has_default_hook_conflict = existing_hooks_path is None and os.path.lexists(
        default_hook_path
    )
    if (has_hooks_path_conflict or has_default_hook_conflict) and not force:
        conflict_label = (
            existing_hooks_path
            if has_hooks_path_conflict and existing_hooks_path
            else "hooks/pre-commit"
        )
        return GateResult(
            "hooks",
            "skip",
            elapsed_ms(started),
            (
                Finding(
                    path=conflict_label,
                    line=None,
                    rule="hooks-conflict",
                    message=f"Existing git hook configuration preserved: {conflict_label}",
                    fix=(
                        f"Add '{CLI_NAME} check --fast' to your existing hook "
                        f"or re-run '{CLI_NAME} init --force'"
                    ),
                ),
            ),
        )

    if dry_run:
        return GateResult(
            "hooks",
            "skip",
            elapsed_ms(started),
            (
                Finding(
                    path=None,
                    line=None,
                    rule="hooks-dry-run",
                    message="Dry run did not update git core.hooksPath",
                    fix=None,
                ),
            ),
        )

    set_hooks_path(safe_root, ".githooks")
    return GateResult("hooks", "pass", elapsed_ms(started))


def run_init(
    repo_root: Path,
    *,
    local: bool = False,
    hooks: bool = False,
    dry_run: bool = False,
    force: bool = False,
    profile: ProfileName = "prod",
    capabilities: tuple[str, ...] | None = None,
    mode: ControlMode = "guided",
    reviewer: ReviewerKind | None = None,
    protect_main: bool = False,
    protect_after_tag: str = "",
) -> tuple[ExitCode, list[GateResult]]:
    """Scaffold Goatmap v2 Markdown structure, goat/config.toml, and optional pre-commit hook."""
    safe_root = ensure_within_root(repo_root, repo_root)
    if not safe_root.exists() or not safe_root.is_dir():
        raise ConfigError(
            f"Directory not found or invalid: {repo_root}",
            fix="Pass an existing directory with -C <dir>.",
        )

    home_resolved: Path | None = None
    try:
        home_resolved = Path.home().resolve()
    except (RuntimeError, OSError):
        home_resolved = None
    if safe_root == safe_root.parent or (
        home_resolved is not None and safe_root == home_resolved
    ):
        raise SafetyError(
            f"Refusing to initialize inside home or filesystem root: {safe_root}",
            fix=f"Run '{CLI_NAME} init' inside a dedicated project repository directory.",
        )

    if local and not is_git_repo(safe_root):
        raise GitError(
            "Target directory is not inside a git repository.",
            fix=f"Run 'git init' before '{CLI_NAME} init --local'.",
        )

    local_exclude_plan: tuple[Path, str | None] | None = (
        _prepare_local_exclude(safe_root) if local else None
    )
    cleaned_tag = protect_after_tag.strip()
    if cleaned_tag.startswith("-") or any(ord(ch) < 32 or ord(ch) == 127 for ch in cleaned_tag):
        raise ConfigError(
            f"Invalid --protect-after-tag value: '{protect_after_tag}'.",
            fix="Pass a git tag glob pattern without a leading '-' or control characters.",
        )
    protect_branches: tuple[str, ...] = (
        ("main", "master") if (protect_main or cleaned_tag) else ()
    )

    effective_reviewer = default_reviewer_for_mode(mode) if reviewer is None else reviewer
    try:
        templates, empty_dirs = get_init_plan(
            profile, local=local, hooks=hooks, capabilities=capabilities
        )
    except ValueError as exc:
        raise ConfigError(
            str(exc),
            fix=(
                f"Run '{CLI_NAME} init --help' for valid --profile, --with, "
                "--mode, and --reviewer values."
            ),
        ) from exc

    dir_started = time.perf_counter()
    dir_targets = [ensure_within_root(safe_root, Path(rel_dir)) for rel_dir in empty_dirs]
    for dir_path in dir_targets:
        if dir_path.exists() and not dir_path.is_dir():
            raise SafetyError(
                f"Expected directory but found non-directory: {dir_path}",
                fix="Remove or rename the conflicting file and retry.",
            )
    dir_duration_ms = elapsed_ms(dir_started)

    files_started = time.perf_counter()
    planned_writes: list[tuple[str, Path, str]] = []
    skipped_findings: list[Finding] = []

    for spec in templates:
        target = ensure_within_root(safe_root, Path(spec.rel_path))
        if target.exists() and not target.is_file():
            raise SafetyError(
                f"Expected regular file but found non-file: {target}",
                fix="Remove or rename the conflicting entry and retry.",
            )

        try:
            template_text = render_template(
                spec.template_name,
                profile=profile,
                capabilities=capabilities,
                mode=mode,
                reviewer=effective_reviewer,
                hooks=hooks and not local,
                protect_branches=protect_branches,
                protect_after_tag=cleaned_tag,
            ).replace("\r\n", "\n")
        except ValueError as exc:
            raise ConfigError(
                str(exc),
                fix=(
                    f"Run '{CLI_NAME} init --help' for valid --profile, "
                    "--mode, and --reviewer values."
                ),
            ) from exc
        if spec.managed_fence:
            existing = (
                read_text_utf8(target, root=safe_root, allow_bom=True)
                if target.exists()
                else None
            )
            # Validate fence markers unconditionally, even with --force or --dry-run.
            rendered = update_fenced_block(existing, template_text)
            existing_norm = existing.replace("\r\n", "\n") if existing is not None else None
            has_fence = existing_norm is not None and any(
                line.strip() == FENCE_START for line in existing_norm.splitlines()
            )
            if existing_norm is None or not has_fence or force:
                if existing_norm is None or existing_norm != rendered:
                    planned_writes.append((spec.rel_path, target, rendered))
                line_count = len(rendered.splitlines())
                if existing_norm is not None and line_count > 80:
                    skipped_findings.append(
                        Finding(
                            path=spec.rel_path,
                            line=None,
                            rule="agents-budget-exceeded",
                            message=(
                                f"{spec.rel_path} has {line_count} lines (> 80) "
                                "after appending Goatmap block"
                            ),
                            fix=(
                                f"Trim legacy content in {spec.rel_path} to <= 80 lines "
                                f"before running '{CLI_NAME} check'"
                            ),
                        )
                    )
            elif existing_norm != rendered:
                skipped_findings.append(
                    Finding(
                        path=spec.rel_path,
                        line=None,
                        rule="init-skipped-existing",
                        message=f"Skipped existing file: {spec.rel_path}",
                        fix=f"{CLI_NAME} init --force",
                    )
                )
            continue

        if not target.exists() or force:
            planned_writes.append((spec.rel_path, target, template_text))
            continue

        current_text = read_text_utf8(
            target, root=safe_root, allow_bom=True, refuse_hardlink=local
        ).replace("\r\n", "\n")
        if current_text != template_text:
            skipped_findings.append(
                Finding(
                    path=spec.rel_path,
                    line=None,
                    rule="init-skipped-existing",
                    message=f"Skipped existing file: {spec.rel_path}",
                    fix=f"{CLI_NAME} init --force",
                )
            )

    if not dry_run:
        dir_apply_started = time.perf_counter()
        for dir_path in dir_targets:
            dir_path.mkdir(parents=True, exist_ok=True)
        dir_duration_ms += elapsed_ms(dir_apply_started)

        for rel_path, target, content in planned_writes:
            atomic_write_text(target, content, root=safe_root)
            if os.name != "nt" and rel_path == _PRE_COMMIT_REL_PATH:
                target.chmod(0o755)
        if local_exclude_plan is not None:
            exclude_path, exclude_content = local_exclude_plan
            if exclude_content is not None:
                refuse_reparse_chain(exclude_path, stop_at=exclude_path.parent.parent)
                atomic_write_text(exclude_path, exclude_content, root=None)

    files_duration_ms = elapsed_ms(files_started)
    directories_result = GateResult("directories", "pass", dir_duration_ms)
    files_result = (
        GateResult("files", "skip", files_duration_ms, tuple(skipped_findings))
        if skipped_findings
        else GateResult("files", "pass", files_duration_ms)
    )
    hooks_result = _configure_hooks(
        safe_root, local=local, hooks=hooks, dry_run=dry_run, force=force
    )
    results = [directories_result, files_result, hooks_result]
    exit_code = (
        ExitCode.FAIL if any(result.status == "fail" for result in results) else ExitCode.PASS
    )
    return exit_code, results
