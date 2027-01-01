"""Read-only repository health, derived works, and git snapshot for `baa status`."""

import time
from pathlib import Path

from baa.core import (
    CLI_NAME,
    CodebaseMapResult,
    ConfigError,
    ConfigNotFoundError,
    ExitCode,
    Finding,
    GateResult,
    GitError,
    SafetyError,
    TrackItemReport,
    build_codebase_map,
    elapsed_ms,
    ensure_within_root,
    find_ownership_overlaps,
    get_current_branch,
    get_dirty_count,
    get_hooks_path,
    get_recent_commits,
    inspect_tracks,
    is_git_repo,
    list_worktrees,
    load_config,
)
from baa.gates import run_camp_guard

_CORE_DOCS = ("goat/LAWS.md", "goat/TRAIL.md", "goat/LEGEND.md")


def _check_core_docs(safe_root: Path) -> GateResult:
    started = time.perf_counter()
    missing_docs = [
        rel
        for rel in _CORE_DOCS
        if not ensure_within_root(safe_root, Path(rel)).is_file()
    ]
    has_agents = ensure_within_root(safe_root, Path("AGENTS.md")).is_file()
    if missing_docs:
        findings = tuple(
            Finding(
                path=rel,
                line=None,
                rule="missing-core-doc",
                message=f"Missing core document: {rel}",
                fix=f"Run '{CLI_NAME} init' to scaffold missing files",
            )
            for rel in missing_docs
        )
        return GateResult("core-docs", "fail", elapsed_ms(started), findings)
    if not has_agents:
        return GateResult(
            "core-docs",
            "skip",
            elapsed_ms(started),
            (
                Finding(
                    path="AGENTS.md",
                    line=None,
                    rule="local-mode-agents-absent",
                    message="AGENTS.md absent (local mode)",
                    fix=None,
                ),
            ),
        )
    return GateResult("core-docs", "pass", elapsed_ms(started))


def _check_hooks(safe_root: Path, *, has_git: bool) -> GateResult:
    started = time.perf_counter()
    if not has_git:
        return GateResult(
            "hooks",
            "skip",
            elapsed_ms(started),
            (
                Finding(
                    path=None,
                    line=None,
                    rule="hooks-not-git",
                    message="Not a git repository",
                    fix=None,
                ),
            ),
        )
    pre_commit = ensure_within_root(safe_root, Path(".githooks/pre-commit"))
    if not pre_commit.is_file():
        return GateResult("hooks", "pass", elapsed_ms(started))
    hooks_path = get_hooks_path(safe_root)
    normalized = (
        hooks_path.replace("\\", "/").removeprefix("./").rstrip("/")
        if hooks_path is not None
        else None
    )
    if normalized == ".githooks":
        return GateResult("hooks", "pass", elapsed_ms(started))
    return GateResult(
        "hooks",
        "skip",
        elapsed_ms(started),
        (
            Finding(
                path=".githooks/pre-commit",
                line=None,
                rule="hooks-not-configured",
                message="git core.hooksPath is not set to .githooks",
                fix="Run 'git config core.hooksPath .githooks'",
            ),
        ),
    )


def _inspect_repo_info(safe_root: Path, *, has_git: bool) -> dict[str, object]:
    if not has_git:
        return {"is_git": False}
    return {
        "is_git": True,
        "branch": get_current_branch(safe_root),
        "dirty": get_dirty_count(safe_root),
        "recent_commits": get_recent_commits(safe_root, limit=3),
        "worktrees": list_worktrees(safe_root),
    }


def run_status(
    repo_root: Path,
    *,
    show_all: bool = False,
    include_map: bool = False,
) -> tuple[
    ExitCode,
    list[GateResult],
    list[TrackItemReport],
    dict[str, object],
    CodebaseMapResult | None,
]:
    """Read-only status report covering config, core docs, hooks, camp-guard, tracks, and git."""
    safe_root = ensure_within_root(repo_root, repo_root)
    if not safe_root.exists() or not safe_root.is_dir():
        raise ConfigError(
            f"Directory not found or invalid: {repo_root}",
            fix="Pass an existing repository directory with -C <dir>.",
        )

    has_git = is_git_repo(safe_root)
    repo_info = _inspect_repo_info(safe_root, has_git=has_git)
    results: list[GateResult] = []
    config = None

    cfg_started = time.perf_counter()
    try:
        config = load_config(safe_root)
        repo_info["capabilities"] = [
            name
            for name, enabled in (
                ("specs", config.capabilities.specs),
                ("briefs", config.capabilities.briefs),
                ("literature", config.capabilities.literature),
            )
            if enabled
        ]
        results.append(GateResult("config", "pass", elapsed_ms(cfg_started)))
    except ConfigNotFoundError as exc:
        results.append(
            GateResult(
                "config",
                "fail",
                elapsed_ms(cfg_started),
                (
                    Finding(
                        path="goat/config.toml",
                        line=None,
                        rule="config-missing",
                        message=exc.message,
                        fix=exc.fix,
                    ),
                ),
            )
        )
    except (ConfigError, SafetyError) as exc:
        results.append(
            GateResult(
                "config",
                "error",
                elapsed_ms(cfg_started),
                (
                    Finding(
                        path="goat/config.toml",
                        line=None,
                        rule="config-error",
                        message=exc.message,
                        fix=exc.fix,
                    ),
                ),
            )
        )

    results.append(_check_core_docs(safe_root))
    results.append(_check_hooks(safe_root, has_git=has_git))

    if config is not None:
        results.append(run_camp_guard(safe_root, config, prune=False))

    tracks_started = time.perf_counter()
    all_tracks: list[TrackItemReport] = []
    try:
        all_tracks = inspect_tracks(
            safe_root,
            config.tracks if config is not None else None,
            commit_check=config.git.commit_check if config is not None else "ancestor",
        )
        error_items = [item for item in all_tracks if item.status == "ERROR"]
        stale_items = [item for item in all_tracks if item.status == "STALE"]
        overlaps = find_ownership_overlaps(all_tracks)
        missing_owns = (
            [
                item
                for item in all_tracks
                if item.status not in {"DONE", "ERROR"} and not item.owns
            ]
            if config is not None and config.tracks.require_owns
            else []
        )
        track_findings: list[Finding] = [
            Finding(
                path=f"goat/tracks/{item.track}/{item.item_id}",
                line=None,
                rule="track-error",
                message=item.detail or "Invalid track item",
                fix="Fix the reported track item structure under goat/tracks/",
            )
            for item in error_items
        ]
        track_findings.extend(
            Finding(
                path=f"goat/tracks/{item.track}/{item.item_id}",
                line=None,
                rule="track-stale",
                message=item.detail or "Plan-SHA mismatch",
                fix="Record a fresh run summary matching the current plan.md SHA",
            )
            for item in stale_items
        )
        track_findings.extend(
            Finding(
                path=f"goat/tracks/{left_key}",
                line=None,
                rule="track-ownership-overlap",
                message=(
                    "Concurrent active tracks own overlapping paths: "
                    f"{left_key} ({left_pat}) and {right_key} ({right_pat})"
                ),
                fix="Assign disjoint Owns paths or serialize with Depends-On",
            )
            for left_key, left_pat, right_key, right_pat in overlaps
        )
        track_findings.extend(
            Finding(
                path=f"goat/tracks/{item.track}/{item.item_id}",
                line=None,
                rule="track-missing-owns",
                message=(
                    f"Active track {item.track}/{item.item_id} is missing "
                    "required Owns header"
                ),
                fix=(
                    "Add '- **Owns:** <path1>, <path2>' to plan.md, "
                    "issue.md, or topic.md"
                ),
            )
            for item in missing_owns
        )
        if error_items:
            results.append(
                GateResult("tracks", "error", elapsed_ms(tracks_started), tuple(track_findings))
            )
        elif stale_items or overlaps or missing_owns:
            results.append(
                GateResult("tracks", "fail", elapsed_ms(tracks_started), tuple(track_findings))
            )
        else:
            results.append(GateResult("tracks", "pass", elapsed_ms(tracks_started)))
    except (SafetyError, GitError, ConfigError) as exc:
        results.append(
            GateResult(
                "tracks",
                "error",
                elapsed_ms(tracks_started),
                (
                    Finding(
                        path="goat/tracks",
                        line=None,
                        rule="tracks-error",
                        message=exc.message,
                        fix=exc.fix,
                    ),
                ),
            )
        )

    visible_tracks = (
        all_tracks if show_all else [item for item in all_tracks if item.status != "DONE"]
    )
    codebase_map: CodebaseMapResult | None = (
        build_codebase_map(safe_root) if include_map else None
    )

    if any(result.status == "error" for result in results):
        exit_code = ExitCode.ERROR
    elif any(result.status == "fail" for result in results):
        exit_code = ExitCode.FAIL
    else:
        exit_code = ExitCode.PASS
    return exit_code, results, visible_tracks, repo_info, codebase_map
