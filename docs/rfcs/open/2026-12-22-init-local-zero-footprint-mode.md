# RFC: Zero-Tracked-File Local Attach Mode (`vibe init --local`)

- **Date:** 2026-12-22
- **TL;DR:** Adopt a 2-phase strategy (greenfield-first now, zero-footprint brownfield later) by adding `vibe init --local` using `.vibe/vibe.toml` fallback, `info/exclude`, and non-destructive hook integration so zero tracked files are touched in host repositories.

## Problem / Trigger

[Context-First Plug-In & Adapt Architecture](../../decisions/2026-12-20-context-first-adapter-architecture.md) already made default `vibe init` non-invasive, but even default `vibe init` still writes repo-root files (`AGENTS.md`, `vibe.toml`, `.vibe/`, `.githooks/pre-commit`) that show up in `git status`, and `init --install-hooks` overwrites `core.hooksPath` (breaking existing `.husky` or `.git/hooks/pre-commit` setups).

Strategy: **Phase 1** targets greenfield repositories (`--with-docs`) to perfect core context routing, `build`/`debug` work ledgers, and verified evidence. **Phase 2** unlocks brownfield and large enterprise repositories as a zero-footprint plug-in adapter without rewriting the core.

## Options & Trade-offs

- **Option A -- Add `--local` flag to `vibe init` closing three concrete gaps:**
  1. Support `.vibe/vibe.toml` fallback in `load_config` when root `vibe.toml` is absent, keeping 100% of local Vibe files inside `.vibe/` and adding only `.vibe/` to `git rev-parse --git-path info/exclude` (zero root files, zero tracked `.gitignore` edits).
  2. Never silently overwrite an existing `core.hooksPath` (such as `.husky`) or pre-existing `.git/hooks/pre-commit`; warn/fail safely and print a one-line `vibe check --stage fast` integration snippet instead.
  3. Never create or mutate tracked `AGENTS.md` / `CLAUDE.md` in `--local` mode (adapt to existing routers via `[paths].routers`).
  Preserves the 3-command CLI and lets Vibe plug into any project invisibly.
- **Option B -- Require repo-wide tracked `vibe.toml` and `AGENTS.md` only:** Simpler mental model for greenfield teams, but creates friction for solo dogfooding or large repos with existing harnesses.

Preference: **Option A**.

## Promotion Criteria

- Complete Phase 1 greenfield hardening (`build`/`debug` ledgers and `vibe check --record`), then dogfood attaching Vibe to an external team or open-source repository where committing Vibe files is not allowed.
- Move this RFC to `docs/rfcs/promoted/` and publish an ADR + updated `cli-contract.md` spec with Windows and POSIX worktree `info/exclude` and existing-hook protection tests.
