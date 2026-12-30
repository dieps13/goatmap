# ADR: Multi-Member and Multi-Agent Concurrency Hardening

- **Date:** 2026-12-30
- **Related:** [Leave a Trail Philosophy, Recorded Checks, and Ancestry Guard](2026-12-29-leave-a-trail-and-recorded-checks.md), [Control-Plane Hardening and Opt-In Branch/Tag Guard](2026-12-28-control-plane-hardening-and-branch-guard.md)

## Context

When multiple human contributors and multiple autonomous agents share one repository, the existing governance harness hits concrete concurrency and PR-workflow failure modes:

1. Concurrent read/check calls run `git` without `GIT_OPTIONAL_LOCKS=0`, causing transient `.git/index.lock` contention.
2. Concurrent `baa check` invocations pruning expired files under `goat/camp/` fail with exit `2` when another process deletes the same file between `iterdir()` and `lstat()`/`unlink()`.
3. Concurrent `baa check --record` calls within the same second can race on filename allocation and overwrite each other's run receipt, and lack an environment default (`GOAT_ACTOR`) for identifying individual agents.
4. Running checks inside a linked `git worktree` cannot locate `<main-repo>/.venv/{Scripts,bin}`, breaking local tool discovery before `PATH`.
5. `read_text_and_sha256` hashes raw bytes, so Windows CRLF checkouts and Linux/macOS LF checkouts compute different `Plan-SHA` digests and trigger false `STALE` failures.
6. Shallow CI clones hide historical commit objects, and squash/rebase PR merges rewrite commit SHAs stored in receipts, causing `DONE` tracks to fall back to `IN_PROGRESS`.
7. `protected-files` and `work_item_guard.py` diff only against `HEAD`, so committed changes on PR branches slip past CI.
8. Parallel tracks have no optional `Owns:` declaration or overlap check, `baa status` does not list linked worktrees, and any single open track lets unrelated contributors bypass `work_item_guard.py`.

Relevant specs updated alongside this decision: `goat/map/specs/features/core/tracks-status.md`, `goat/map/specs/features/core/cli-contract.md`, and `goat/map/specs/features/core/camp-guard.md`.

## Decision

1. **Disable optional Git locks:** Set `GIT_OPTIONAL_LOCKS=0` in `run_git()` and `work_item_guard.py` so concurrent read-only checks do not contend for `.git/index.lock`.
2. **Tolerate concurrent TTL pruning in `camp-guard`:** Ignore `FileNotFoundError` during `lstat()`/`unlink()` and skip entries that vanish before classification (`os.path.lexists`), while still failing closed on permission and other OS errors.
3. **Exclusive receipt creation and `GOAT_ACTOR`:** Add `atomic_create_new_text()` using OS-level `O_CREAT | O_EXCL` so `--record` retries suffixes (`_1`, `_2`, ...) without ever overwriting an existing receipt. Resolve actor from `--actor`, then `GOAT_ACTOR`, then `"agent"`.
4. **Linked worktree `.venv` fallback:** Extend `resolve_executable()` to inspect a linked worktree `.git` file and `commondir` (refusing symlinks/reparse points) and probe `<main-repo>/.venv/{Scripts,bin}` after `cwd/.venv` and before `PATH`.
5. **LF-normalized `Plan-SHA`:** Normalize `\r\n` and `\r` to `\n` before hashing in `read_text_and_sha256(..., normalize_eol=True)` so CRLF and LF checkouts produce identical digests.
6. **Shallow clone handling and opt-in `[git].commit_check`:** Add `commit_check = "ancestor" | "tracked"` (default `"ancestor"`) under `[git]`. On shallow clones under `"ancestor"`, accept a commit SHA if the object exists locally or if the receipt/step file is committed cleanly in `HEAD`. Under `"tracked"`, accept `DONE` when either ancestry holds or the receipt/step file is committed cleanly in `HEAD` (supporting squash/rebase merge workflows). Keep symbolic refs (`HEAD`, `main`, etc.) rejected unconditionally. Set `fetch-depth: 0` in `.github/workflows/ci.yml`.
7. **Merge-base PR diffing (`--base <ref>` and `GOAT_BASE_REF`):** Add `--base <ref>` to `baa check`, compute `git merge-base <base> HEAD` in `get_diff_name_status(..., base=...)`, and pass `GOAT_BASE_REF` to `goat/gear/*.py` so `protected-files` and `work_item_guard.py` inspect PR branch commits without flagging newer commits on the base branch.
8. **Optional `Owns:` header, overlap check, and worktree visibility:** Allow optional `Owns:` glob/path headers on `plan.md`, `issue.md`, and `topic.md` (rejecting absolute paths, drive-relative paths, or `..`). Add `find_ownership_overlaps()` to fail `tracks-health` and `baa status` (`track-ownership-overlap`, exit `1`) when two concurrent active tracks (neither `DONE`/`ERROR` and not transitively ordered by `Depends-On`) declare overlapping paths. Include `list_worktrees()` in `baa status` (text when `> 1` worktree, always in `--json`).
9. **Ownership-aware `work_item_guard.py`:** Read `GOAT_BASE_REF`, respect `[git].commit_check` and shallow clones, and when all open tracks declare `Owns:`, require every changed `src/` or `skills/` file to match an open track's `Owns:` pattern (falling back to legacy behavior if any open track omits `Owns:`).
10. **Interface exports:** Export `atomic_create_new_text`, `find_ownership_overlaps`, and `list_worktrees` from `baa.core` and `tach.toml`.

## Consequences

- Multiple agents and contributors can run `baa status`, `baa check`, and `baa check --record` concurrently with zero lock files and zero overwritten receipts.
- Windows, macOS, and Linux checkouts agree on `Plan-SHA` values without false `STALE` alerts.
- CI catches committed edits to protected files and unowned `src/`/`skills/` edits via `--base origin/main` while remaining compatible with squash/rebase workflows when teams opt in to `[git].commit_check = "tracked"`.
- Repositories that omit `Owns:`, `--base`, and `commit_check` keep existing backwards-compatible defaults.
