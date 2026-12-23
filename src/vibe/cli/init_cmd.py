"""Repository scaffolding and manifest initialization for `vibe init`."""

import hashlib
import os
import time
from pathlib import Path, PurePosixPath

from vibe.assets import (
    CORE_INIT_TEMPLATES,
    DOCS_EMPTY_DIRS,
    DOCS_INIT_TEMPLATES,
    TemplateSpec,
    load_template,
)
from vibe.core import (
    CLI_NAME,
    CONFIG_FILENAME,
    MANIFEST_FILENAME,
    STATE_DIR,
    ConfigError,
    ExitCode,
    Finding,
    GateResult,
    GitError,
    SafetyError,
    atomic_write_text,
    ensure_within_root,
    get_hooks_path,
    is_git_repo,
    load_manifest,
    read_text_utf8,
    run_git,
    set_hooks_path,
    sha256_file,
    update_fenced_block,
    write_manifest,
)

_PRE_COMMIT_REL_PATH = ".githooks/pre-commit"
_COMMIT_MSG_REL_PATH = ".githooks/commit-msg"
_COMMIT_MSG_TEMPLATE_NAME = "githooks_commit-msg.tmpl"
_DISALLOWED_REPARSE_TAGS = frozenset({
    0xA0000003,  # IO_REPARSE_TAG_MOUNT_POINT (junction)
    0xA000000C,  # IO_REPARSE_TAG_SYMLINK
    0xA000001D,  # IO_REPARSE_TAG_LX_SYMLINK (WSL symlink)
})


def _elapsed_ms(started_at: float) -> int:
    return max(0, int((time.perf_counter() - started_at) * 1000))


def _resolve_git_path_via_cli(safe_root: Path, rel_path: str) -> Path:
    is_drive_relative = (
        len(rel_path) >= 2 and rel_path[0].isalpha() and rel_path[1] == ":"
    )
    if (
        not rel_path
        or rel_path != rel_path.strip()
        or any(ord(ch) < 32 or ord(ch) == 127 for ch in rel_path)
        or rel_path.startswith("-")
        or "\\" in rel_path
        or bool(Path(rel_path).drive)
        or is_drive_relative
        or Path(rel_path).is_absolute()
        or PurePosixPath(rel_path).is_absolute()
        or ".." in PurePosixPath(rel_path).parts
    ):
        raise GitError(
            f"Invalid git path: '{rel_path}'.",
            fix="Pass a normalized POSIX relative git path without '..' or backslashes.",
        )
    proc = run_git(safe_root, ["rev-parse", "--git-path", rel_path])
    raw = proc.stdout.strip()
    if proc.returncode != 0 or not raw:
        detail = proc.stderr.strip() or f"exit code {proc.returncode}"
        raise GitError(
            f"Failed to resolve git path '{rel_path}': {detail}",
            fix="Ensure the target directory is inside a git repository and retry.",
        )
    raw_path = Path(raw)
    return raw_path if raw_path.is_absolute() else (safe_root / raw_path)


def _refuse_reparse_chain(path: Path, stop_at: Path | None = None) -> None:
    """Refuse symlinks and Windows reparse points on path and its parent chain."""
    stop_norm = (
        os.path.normcase(os.path.normpath(str(stop_at))) if stop_at is not None else None
    )
    current = path
    while True:
        if current.is_symlink():
            raise SafetyError(
                f"Symlink or junction refused: {current}",
                fix="Replace symlinks or directory junctions with regular files or directories.",
            )
        stat_result: os.stat_result | None = None
        try:
            stat_result = os.lstat(current)
        except FileNotFoundError:
            stat_result = None
        except OSError as exc:
            raise SafetyError(
                f"Cannot inspect path metadata for {current}: {exc}",
                fix="Check directory permissions and remove inaccessible links.",
            ) from exc
        if stat_result is not None:
            reparse_tag: object = getattr(stat_result, "st_reparse_tag", 0)
            if isinstance(reparse_tag, int) and reparse_tag in _DISALLOWED_REPARSE_TAGS:
                raise SafetyError(
                    f"Symlink or junction refused: {current}",
                    fix=(
                        "Replace symlinks or directory junctions with regular files "
                        "or directories."
                    ),
                )
        if stop_norm is not None:
            cur_norm = os.path.normcase(os.path.normpath(str(current)))
            if cur_norm == stop_norm:
                break
        if current == current.parent:
            break
        current = current.parent


def _prepare_local_exclude(safe_root: Path) -> tuple[Path, str | None]:
    """Validate git info/exclude and return (path, updated_content or None if present)."""
    exclude_path = _resolve_git_path_via_cli(safe_root, "info/exclude")
    # Walk exclude, its info/ directory, and the git dir without tripping on OS-level parents.
    _refuse_reparse_chain(exclude_path, stop_at=exclude_path.parent.parent)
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
    entry = f"{STATE_DIR}/"
    if any(line.rstrip(" \t") in {entry, STATE_DIR} for line in existing.splitlines()):
        return exclude_path, None
    normalized = existing.replace("\r\n", "\n")
    sep = "" if (not normalized or normalized.endswith("\n")) else "\n"
    return exclude_path, f"{normalized}{sep}{entry}\n"


def run_init(
    repo_root: Path,
    *,
    dry_run: bool = False,
    force: bool = False,
    with_docs: bool = False,
    install_hooks: bool = False,
    with_commit_hook: bool = False,
    local: bool = False,
) -> tuple[ExitCode, list[GateResult]]:
    """Scaffold Vibe files, manifest ledger, optional starter docs, and optional git hooks."""
    if local and (with_docs or install_hooks or with_commit_hook):
        raise ConfigError(
            (
                "--local cannot be combined with --with-docs, "
                "--install-hooks, or --with-commit-hook."
            ),
            fix=(
                f"Run '{CLI_NAME} init --local' without --with-docs, "
                "--install-hooks, or --with-commit-hook."
            ),
        )

    local_config_rel = f"{STATE_DIR}/{CONFIG_FILENAME}"
    user_owned_config_rel = local_config_rel if local else CONFIG_FILENAME
    if local:
        templates: tuple[TemplateSpec, ...] = (
            TemplateSpec(local_config_rel, "vibe.toml.tmpl"),
            TemplateSpec(f"{STATE_DIR}/.gitignore", "vibe_gitignore.tmpl"),
        )
        empty_dirs: tuple[str, ...] = ()
    else:
        base_templates = (
            (*CORE_INIT_TEMPLATES, *DOCS_INIT_TEMPLATES) if with_docs else CORE_INIT_TEMPLATES
        )
        templates = (
            (*base_templates, TemplateSpec(_COMMIT_MSG_REL_PATH, _COMMIT_MSG_TEMPLATE_NAME))
            if with_commit_hook
            else base_templates
        )
        empty_dirs = DOCS_EMPTY_DIRS if with_docs else ()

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

    if install_hooks and not is_git_repo(safe_root):
        raise GitError(
            "Target directory is not inside a git repository.",
            fix=f"Run 'git init' before '{CLI_NAME} init --install-hooks'.",
        )

    local_exclude_plan: tuple[Path, str | None] | None = (
        _prepare_local_exclude(safe_root) if local else None
    )

    prior_manifest: dict[str, str]
    try:
        loaded = load_manifest(safe_root)
        prior_manifest = {} if loaded is None else loaded
    except SafetyError:
        raise
    except ConfigError:
        if not force:
            raise
        prior_manifest = {}

    manifest_path = ensure_within_root(safe_root, safe_root / STATE_DIR / MANIFEST_FILENAME)
    if manifest_path.exists() and not manifest_path.is_file():
        raise ConfigError(
            f"{STATE_DIR}/{MANIFEST_FILENAME} is not a regular file.",
            fix=f"Remove or replace {STATE_DIR}/{MANIFEST_FILENAME} with a regular file.",
        )

    dir_started = time.perf_counter()
    dir_targets = [ensure_within_root(safe_root, Path(rel_dir)) for rel_dir in empty_dirs]
    for dir_path in dir_targets:
        if dir_path.exists() and not dir_path.is_dir():
            raise SafetyError(
                f"Expected directory but found non-directory: {dir_path}",
                fix="Remove or rename the conflicting file and retry.",
            )
    dir_duration_ms = _elapsed_ms(dir_started)

    files_started = time.perf_counter()
    planned_writes: list[tuple[str, Path, str]] = []
    tracked_targets: list[tuple[str, Path]] = []
    skipped_findings: list[Finding] = []
    skipped_paths: set[str] = set()

    for spec in templates:
        target = ensure_within_root(safe_root, Path(spec.rel_path))
        if target.exists() and not target.is_file():
            raise SafetyError(
                f"Expected regular file but found non-file: {target}",
                fix="Remove or rename the conflicting entry and retry.",
            )

        template_text = load_template(spec.template_name)
        if spec.managed_fence:
            existing = (
                read_text_utf8(target, root=safe_root, allow_bom=True)
                if target.exists()
                else None
            )
            # Validate fence markers unconditionally, even under --force or --dry-run.
            rendered = update_fenced_block(existing, template_text)
            if existing is None or existing != rendered:
                planned_writes.append((spec.rel_path, target, rendered))
            tracked_targets.append((spec.rel_path, target))
            continue

        rendered = template_text.replace("\r\n", "\n")
        rendered_hash = hashlib.sha256(rendered.encode("utf-8")).hexdigest()
        if not target.exists() or force:
            planned_writes.append((spec.rel_path, target, rendered))
            tracked_targets.append((spec.rel_path, target))
            continue

        current_hash = sha256_file(target, root=safe_root, refuse_hardlink=local)
        if current_hash == rendered_hash:
            tracked_targets.append((spec.rel_path, target))
        elif spec.rel_path in prior_manifest and current_hash == prior_manifest[spec.rel_path]:
            planned_writes.append((spec.rel_path, target, rendered))
            tracked_targets.append((spec.rel_path, target))
        else:
            skipped_paths.add(spec.rel_path)
            skipped_findings.append(
                Finding(
                    path=spec.rel_path,
                    line=None,
                    rule="init-skipped-existing",
                    message=f"Skipped modified or unmanaged file: {spec.rel_path}",
                    fix=f"{CLI_NAME} init --force",
                )
            )

    if not dry_run:
        dir_apply_started = time.perf_counter()
        for dir_path in dir_targets:
            dir_path.mkdir(parents=True, exist_ok=True)
        dir_duration_ms += _elapsed_ms(dir_apply_started)

        for rel_path, target, content in planned_writes:
            atomic_write_text(target, content, root=safe_root)
            if os.name != "nt" and rel_path in {_PRE_COMMIT_REL_PATH, _COMMIT_MSG_REL_PATH}:
                target.chmod(0o755)
        if local_exclude_plan is not None:
            exclude_path, exclude_content = local_exclude_plan
            if exclude_content is not None:
                _refuse_reparse_chain(exclude_path, stop_at=exclude_path.parent.parent)
                atomic_write_text(exclude_path, exclude_content, root=None)

    files_duration_ms = _elapsed_ms(files_started)
    directories_result = GateResult("directories", "pass", dir_duration_ms)
    files_result = (
        GateResult("files", "skip", files_duration_ms, tuple(skipped_findings))
        if skipped_findings
        else GateResult("files", "pass", files_duration_ms)
    )

    manifest_started = time.perf_counter()
    if not dry_run:
        # vibe.toml is user-owned config (protected by config-protection, not manifest drift).
        final_manifest: dict[str, str] = dict(prior_manifest)
        final_manifest.pop(user_owned_config_rel, None)
        for rel_path, target in tracked_targets:
            if rel_path not in skipped_paths and rel_path != user_owned_config_rel:
                final_manifest[rel_path] = sha256_file(target, root=safe_root)
        write_manifest(safe_root, final_manifest)
    manifest_result = GateResult("manifest", "pass", _elapsed_ms(manifest_started))

    hooks_started = time.perf_counter()
    if local:
        hooks_result = GateResult(
            "hooks",
            "skip",
            _elapsed_ms(hooks_started),
            (
                Finding(
                    path=None,
                    line=None,
                    rule="hooks-local-manual",
                    message="Local mode left git hooks untouched",
                    fix=f"Add '{CLI_NAME} check --stage fast' to your existing pre-commit hook",
                ),
            ),
        )
    elif install_hooks:
        hooks_cfg_proc = run_git(safe_root, ["config", "--get", "core.hooksPath"])
        if hooks_cfg_proc.returncode == 0:
            existing_hooks_path: str | None = hooks_cfg_proc.stdout.strip()
        elif hooks_cfg_proc.returncode == 1 and not hooks_cfg_proc.stderr.strip():
            existing_hooks_path = None
        else:
            existing_hooks_path = get_hooks_path(safe_root)
        normalized_hooks_path = (
            existing_hooks_path.replace("\\", "/").removeprefix("./").rstrip("/")
            if existing_hooks_path is not None
            else None
        )
        pre_commit_path = _resolve_git_path_via_cli(safe_root, "hooks/pre-commit")
        check_commit_msg_conflict = with_commit_hook or os.path.lexists(
            safe_root / _COMMIT_MSG_REL_PATH
        )
        commit_msg_hook_path = (
            _resolve_git_path_via_cli(safe_root, "hooks/commit-msg")
            if check_commit_msg_conflict
            else None
        )
        hooks_path_conflict = (
            normalized_hooks_path is not None and normalized_hooks_path != ".githooks"
        )
        pre_commit_conflict = existing_hooks_path is None and os.path.lexists(pre_commit_path)
        commit_msg_conflict = (
            existing_hooks_path is None
            and commit_msg_hook_path is not None
            and os.path.lexists(commit_msg_hook_path)
        )
        if (hooks_path_conflict or pre_commit_conflict or commit_msg_conflict) and not force:
            conflict_fix = (
                f"Add '{CLI_NAME} check --stage fast' to your existing hook "
                "or re-run with --force"
            )
            if hooks_path_conflict and existing_hooks_path is not None:
                conflict_label = existing_hooks_path if existing_hooks_path else "<empty>"
                conflict_msg = f"Existing git core.hooksPath configured: {conflict_label}"
            elif pre_commit_conflict:
                conflict_label = "hooks/pre-commit"
                conflict_msg = "Existing pre-commit hook found at hooks/pre-commit"
            else:
                conflict_label = "hooks/commit-msg"
                conflict_msg = "Existing commit-msg hook found at hooks/commit-msg"
                conflict_fix = (
                    f'Add \'{CLI_NAME} check --gate commit-check --commit-msg-file="$1"\' '
                    "to your existing hook or re-run with --force"
                )
            hooks_result = GateResult(
                "hooks",
                "fail",
                _elapsed_ms(hooks_started),
                (
                    Finding(
                        path=conflict_label,
                        line=None,
                        rule="hooks-conflict",
                        message=conflict_msg,
                        fix=conflict_fix,
                    ),
                ),
            )
        else:
            if not dry_run and normalized_hooks_path != ".githooks":
                set_hooks_path(safe_root, ".githooks")
            hooks_result = GateResult("hooks", "pass", _elapsed_ms(hooks_started))
    else:
        hooks_result = GateResult(
            "hooks",
            "skip",
            _elapsed_ms(hooks_started),
            (
                Finding(
                    path=None,
                    line=None,
                    rule="hooks-not-installed",
                    message="git core.hooksPath was not modified",
                    fix=f"{CLI_NAME} init --install-hooks",
                ),
            ),
        )

    results = [directories_result, files_result, manifest_result, hooks_result]
    exit_code = (
        ExitCode.FAIL if any(result.status == "fail" for result in results) else ExitCode.PASS
    )
    return exit_code, results
