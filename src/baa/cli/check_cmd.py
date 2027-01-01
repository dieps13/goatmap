"""Check execution orchestration and receipt recording for `baa check`."""

import os
import re
import time
import unicodedata
from datetime import UTC, datetime
from pathlib import Path

from baa.core import (
    TRACKS_DIR_REL_PATH,
    ConfigError,
    ExitCode,
    Finding,
    GateResult,
    GitError,
    SafetyError,
    TracksConfig,
    atomic_create_new_text,
    elapsed_ms,
    ensure_within_root,
    get_current_branch,
    get_dirty_count,
    get_head_commit,
    is_git_repo,
    load_config,
    read_text_and_sha256,
    run_git,
    validate_git_ref,
)
from baa.gates import run_checks

_ACTOR_RE = re.compile(r"^[A-Za-z0-9._-]+$")


def _slugify_actor(raw: str) -> str | None:
    replaced = raw.replace("\u0111", "d").replace("\u0110", "D")
    decomposed = unicodedata.normalize("NFKD", replaced)
    ascii_only = decomposed.encode("ascii", "ignore").decode("ascii").lower()
    slug = re.sub(r"[^a-z0-9._-]+", "-", ascii_only).strip("-._")[:32].rstrip("-._")
    if slug and _ACTOR_RE.match(slug) is not None:
        return slug
    return None


def _resolve_default_actor(safe_root: Path, explicit_actor: str | None) -> str:
    if explicit_actor is not None:
        return explicit_actor
    env_actor = os.environ.get("GOAT_ACTOR")
    if env_actor:
        return env_actor
    if is_git_repo(safe_root):
        try:
            proc = run_git(safe_root, ["config", "--get", "user.name"])
        except GitError:
            proc = None
        if proc is not None and proc.returncode == 0:
            raw_name = proc.stdout.strip()
            if raw_name:
                slug = _slugify_actor(raw_name)
                if slug is not None:
                    return slug
    return "agent"


def _resolve_record_target(
    safe_root: Path,
    record: str,
    actor: str,
    tracks_config: TracksConfig,
    *,
    fast: bool,
    only: str | None,
) -> tuple[str, str, Path, Path, str]:
    if fast or only is not None:
        raise ConfigError(
            "--record requires a full 'baa check' without --fast or --only.",
            fix="Re-run 'baa check --record <track>/<id>' without --fast or --only.",
        )
    clean_actor = actor.strip()
    if not clean_actor or not clean_actor.isascii() or _ACTOR_RE.match(clean_actor) is None:
        raise ConfigError(
            f"Invalid --actor value: '{actor}'.",
            fix="Pass an ASCII actor label using only letters, digits, '.', '_', or '-'.",
        )
    normalized = (
        record.strip().replace("\\", "/").removeprefix(f"{TRACKS_DIR_REL_PATH}/").strip("/")
    )
    parts = [part for part in normalized.split("/") if part]
    if (
        len(parts) != 2
        or any(part in {".", ".."} or part.startswith("-") for part in parts)
        or not normalized.isascii()
    ):
        raise ConfigError(
            f"Invalid --record target: '{record}'.",
            fix=(
                "Pass a plan track target formatted as '<track>/<id>' "
                "(e.g. build/2026-12-29-demo)."
            ),
        )
    track_name, item_id = parts
    if track_name not in tracks_config.plan_tracks:
        allowed = ", ".join(tracks_config.plan_tracks) or "(none)"
        raise ConfigError(
            f"Track '{track_name}' is not a plan track ({allowed}).",
            fix="Pass a plan track item such as 'build/<id>' to --record.",
        )

    item_dir = ensure_within_root(safe_root, Path(TRACKS_DIR_REL_PATH) / track_name / item_id)
    plan_path = ensure_within_root(safe_root, item_dir / "plan.md")
    if not plan_path.exists() or not plan_path.is_file():
        raise ConfigError(
            f"Missing plan.md for track target '{track_name}/{item_id}'.",
            fix=f"Create {TRACKS_DIR_REL_PATH}/{track_name}/{item_id}/plan.md before recording.",
        )
    runs_dir = ensure_within_root(safe_root, item_dir / "runs")
    if runs_dir.exists() and not runs_dir.is_dir():
        raise SafetyError(
            f"Expected directory but found non-directory: {runs_dir}",
            fix="Replace the conflicting entry with a regular runs/ directory.",
        )
    _plan_text, full_sha = read_text_and_sha256(
        plan_path, root=safe_root, allow_bom=True, refuse_hardlink=True
    )
    return f"{track_name}/{item_id}", clean_actor, runs_dir, plan_path, full_sha[:8].lower()


def _write_unique_run_receipt(
    runs_dir: Path,
    actor: str,
    content: str,
    safe_root: Path,
) -> Path:
    stamp = datetime.now(UTC).strftime("%Y-%m-%d_%H%M%S_%f")
    base = f"{stamp}_{actor}"
    for idx in range(10_000):
        name = f"{base}.md" if idx == 0 else f"{base}_{idx:04d}.md"
        candidate = ensure_within_root(safe_root, runs_dir / name)
        if atomic_create_new_text(candidate, content, root=safe_root):
            return candidate
    raise SafetyError(
        f"Could not allocate unique run receipt filename in {runs_dir}.",
        fix="Remove excessive same-second receipts and retry.",
    )


def _render_run_receipt(
    *,
    target_label: str,
    plan_sha: str,
    actor: str,
    result_val: str,
    commit_val: str,
    branch: str,
    dirty: int,
    results: list[GateResult],
) -> str:
    safe_branch = "".join(ch if 32 <= ord(ch) < 127 else "?" for ch in branch)
    lines = [
        f"# Run Receipt: {target_label}",
        "",
        f"- **Plan-SHA:** {plan_sha}",
        f"- **Actor:** {actor}",
        f"- **Result:** {result_val}",
        f"- **Commit:** {commit_val}",
        "- **Recorded-By:** `baa check --record`",
        f"- **Branch:** `{safe_branch}` (dirty={dirty})",
        "",
        "## Verification",
        "",
        "| Check | Status | Issues | Time |",
        "| :--- | :--- | ---: | ---: |",
    ]
    for item in results:
        lines.append(
            f"| `{item.id}` | {item.status} | {len(item.findings)} "
            f"| {item.duration_ms / 1000:.2f}s |"
        )
    return "\n".join(lines) + "\n"


def run_check(
    repo_root: Path,
    *,
    fast: bool = False,
    only: str | None = None,
    allow_protected: bool = False,
    allow_main: bool = False,
    record: str | None = None,
    actor: str | None = None,
    base: str | None = None,
) -> tuple[ExitCode, list[GateResult]]:
    """Load goat/config.toml and run the 7 core checks plus configured commands."""
    safe_root = ensure_within_root(repo_root, repo_root)
    if not safe_root.exists() or not safe_root.is_dir():
        raise ConfigError(
            f"Directory not found or invalid: {repo_root}",
            fix="Pass an existing repository directory with -C <dir>.",
        )

    config = load_config(safe_root)
    effective_base = (
        base if base is not None else (os.environ.get("GOAT_BASE_REF", "").strip() or None)
    )
    if effective_base is not None and is_git_repo(safe_root):
        validate_git_ref(safe_root, effective_base)

    resolved_actor = _resolve_default_actor(safe_root, actor)
    record_ctx: tuple[str, str, Path, Path, str] | None = (
        _resolve_record_target(
            safe_root,
            record,
            resolved_actor,
            config.tracks,
            fast=fast,
            only=only,
        )
        if record is not None
        else None
    )

    effective_allow_protected = allow_protected or os.environ.get("GOAT_ALLOW_PROTECTED") == "1"
    effective_allow_main = allow_main or os.environ.get("GOAT_ALLOW_MAIN") == "1"
    results = run_checks(
        safe_root,
        config,
        fast=fast,
        only=only,
        allow_protected=effective_allow_protected,
        allow_main=effective_allow_main,
        base=effective_base,
    )
    if any(result.status == "error" for result in results):
        exit_code = ExitCode.ERROR
    elif any(result.status == "fail" for result in results):
        exit_code = ExitCode.FAIL
    else:
        exit_code = ExitCode.PASS

    if record_ctx is not None:
        rec_started = time.perf_counter()
        target_label, clean_actor, runs_dir, _plan_path, plan_sha = record_ctx
        if is_git_repo(safe_root):
            dirty = get_dirty_count(safe_root)
            head = get_head_commit(safe_root)
            branch = get_current_branch(safe_root)
        else:
            dirty = 0
            head = None
            branch = "(no-git)"
        commit_val = (
            head[:7]
            if (exit_code == ExitCode.PASS and dirty == 0 and head is not None)
            else "-"
        )
        result_val = "pass" if exit_code == ExitCode.PASS else "fail"
        runs_dir.mkdir(parents=True, exist_ok=True)
        content = _render_run_receipt(
            target_label=target_label,
            plan_sha=plan_sha,
            actor=clean_actor,
            result_val=result_val,
            commit_val=commit_val,
            branch=branch,
            dirty=dirty,
            results=results,
        )
        run_path = _write_unique_run_receipt(runs_dir, clean_actor, content, safe_root)
        rel_run = run_path.relative_to(safe_root).as_posix()
        results.append(
            GateResult(
                "record",
                "pass",
                elapsed_ms(rec_started),
                (
                    Finding(
                        path=rel_run,
                        line=None,
                        rule="run-recorded",
                        message=f"result={result_val}, commit={commit_val}, plan={plan_sha}",
                        fix=None,
                    ),
                ),
            )
        )

    return exit_code, results
