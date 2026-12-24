# RFC: Conventional Commits Gate (`commit-check`)

- **Date:** 2026-12-16
- **TL;DR:** Add a deterministic `commit-check` core gate wired to `.githooks/commit-msg` to enforce Conventional Commits automatically.

## Problem / Trigger

`docs/rules/commit.md` currently relies on human review in v0.1. Automating format checks in a `commit-msg` hook prevents non-standard commit messages without consuming review turns.

## Options & Trade-offs

- **Option A -- Add `commit-check` as an optional core gate under `vibe check`:** Accept `--commit-msg-file <path>` (invoked from `.githooks/commit-msg`) without adding a new top-level CLI verb. Reuses strict `0`/`1`/`2` exit codes and `--json` formatting.
- **Option B -- Add a standalone `vibe commit-check` command:** Slightly shorter hook command, but spends a top-level verb slot for a single-purpose check.

Preference: **Option A**.

## Promotion Criteria

- Dogfooding v0.1 (`0e8b09f`) shows recurring commit-message format drift or desire to automate `docs/rules/commit.md`.
- Move this RFC to `docs/rfcs/promoted/` and write `docs/specs/features/gates/commit-check.md` with `good`/`bad` commit message fixtures and opt-in hook template updates.
