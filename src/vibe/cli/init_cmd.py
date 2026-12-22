"""Repository scaffolding and manifest initialization for `vibe init`."""

import hashlib
import os
import time
from pathlib import Path

from vibe.assets import (
    CORE_INIT_TEMPLATES,
    DOCS_EMPTY_DIRS,
    DOCS_INIT_TEMPLATES,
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
    is_git_repo,
    load_manifest,
    read_text_utf8,
    set_hooks_path,
    sha256_file,
    update_fenced_block,
    write_manifest,
)

_PRE_COMMIT_REL_PATH = ".githooks/pre-commit"


def _elapsed_ms(started_at: float) -> int:
    return max(0, int((time.perf_counter() - started_at) * 1000))


def run_init(
    repo_root: Path,
    *,
    dry_run: bool = False,
    force: bool = False,
    with_docs: bool = False,
    install_hooks: bool = False,
) -> tuple[ExitCode, list[GateResult]]:
    """Scaffold Vibe files, manifest ledger, optional starter docs, and optional git hooks."""
    templates = (*CORE_INIT_TEMPLATES, *DOCS_INIT_TEMPLATES) if with_docs else CORE_INIT_TEMPLATES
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

    if install_hooks and not is_git_repo(safe_root):
        raise GitError(
            "Target directory is not inside a git repository.",
            fix=f"Run 'git init' before '{CLI_NAME} init --install-hooks'.",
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

        current_hash = sha256_file(target, root=safe_root)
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
            if os.name != "nt" and rel_path == _PRE_COMMIT_REL_PATH:
                target.chmod(0o755)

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
        final_manifest.pop(CONFIG_FILENAME, None)
        for rel_path, target in tracked_targets:
            if rel_path not in skipped_paths and rel_path != CONFIG_FILENAME:
                final_manifest[rel_path] = sha256_file(target, root=safe_root)
        write_manifest(safe_root, final_manifest)
    manifest_result = GateResult("manifest", "pass", _elapsed_ms(manifest_started))

    hooks_started = time.perf_counter()
    if install_hooks:
        if not dry_run:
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

    return ExitCode.PASS, [directories_result, files_result, manifest_result, hooks_result]
