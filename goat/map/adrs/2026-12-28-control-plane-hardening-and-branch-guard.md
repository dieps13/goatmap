# ADR: Control-Plane Hardening and Opt-In Branch/Tag Guard

- **Status:** Accepted
- **Date:** 2026-12-28
- **Related:** [v2 Markdown Context OS and Minimal 3-Command CLI](2026-12-24-v2-markdown-context-os-and-minimal-cli.md), [v0.3 Profiles and Control Modes](2026-12-24-v0-3-profiles-and-control-modes.md)

## Context

Governance audits exposed five operational gaps in the control plane:

1. `AGENTS.md` did not mandate running `baa status` and checking the active git branch before Gate 1, allowing sessions to proceed without verifying active tracks or branch safety.
2. `baa check` never called `inspect_tracks()`, so `STALE` or `ERROR` tracks could slip past pre-commit and full verification.
3. No reusable check flagged substantial `src/` or `skills/` edits made without an active track under `goat/tracks/`.
4. No built-in guard prevented accidental direct commits to `main`/`master` before review, which led to avoidable history resets.
5. `TRAIL.md` did not separate lightweight fixes (`fix/`), features (`feat/` with optional worktrees), and throwaway explorations (`spike/`).

## Decision

1. **Add two core checks to `CORE_CHECK_IDS` (5 -> 7):**
   - `tracks-health`: fails (`exit 1`) on any `STALE` (`track-stale`) or `ERROR` (`track-error`) track across `goat/tracks/`. Runs in both `baa check --fast` and full `baa check`.
   - `branch-guard`: reads optional `[git]` settings (`protect_branches`, `protect_after_tag`) from `goat/config.toml`. Runs in both `--fast` and full checks. Fails (`exit 1`, rule `protected-branch`) when the active branch is listed in `protect_branches`, unless `--allow-main` / `GOAT_ALLOW_MAIN=1` is set or `protect_after_tag` is configured and zero git tags match that pattern.
2. **Keep `[git]` strictly opt-in and backwards-compatible:**
   - Default `protect_branches = ()` and `protect_after_tag = ""` when `[git]` is omitted so existing repos and `--mode strict` without flags are unaffected.
   - Add `--protect-main` and `--protect-after-tag <glob>` to `baa init`, and `--allow-main` (plus `GOAT_ALLOW_MAIN=1`) to `baa check`.
   - Keep `list_matching_tags(repo_root, pattern)` safe (`git tag -l -- <pattern>`, `shell=False`, reject leading `-` and control characters).
3. **Keep track-coverage enforcement in a gear check (`04_work_item_guard.py`) and optional pack (`packs/checks/work_item_guard.py`):**
   - Warn/fail full `baa check` when `> 2` changed/untracked files live under `src/` or `skills/` with no track changes and no active open track.
4. **Harden agent boot and branch/worktree guidance:**
   - Require `baa status` plus active branch/worktree checks before Gate 1 across `AGENTS.md`, `goat/LAWS.md`, `goat/TRAIL.md`, and the matching `init` templates.
   - Keep zero runtime dependencies (`Python >= 3.11` stdlib only) and the existing 3 CLI subcommands (`init`, `status`, `check`).

## Consequences

- `baa check` and `.githooks/pre-commit` (`baa check --fast`) catch `STALE`/`ERROR` tracks and opt-in protected-branch commits automatically.
- Teams can start lightweight on `main` and automatically activate branch protection once a release/milestone tag matching `protect_after_tag` (for example `v*`) exists.
- Dogfooding repos opt in explicitly via `goat/config.toml` (`[git]`) and `goat/gear/04_work_item_guard.py` without breaking zero-config users.
