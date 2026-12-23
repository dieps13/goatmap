# RFC: Shortcut Technical Debt Gate (`shortcut-debt`)

- **Date:** 2026-12-16
- **TL;DR:** Scan `shortcut: <limit>, <when to upgrade>` comments and flag undocumented or rotting shortcuts (`no-trigger`).

## Problem / Trigger

Intentional pragmatic shortcuts tend to rot silently when their ceiling or upgrade trigger is never tracked (`ponytail-debt`). A deterministic stdlib scanner keeps deferred debt visible without external issue-tracker coupling.

## Options & Trade-offs

- **Option A -- Expose `shortcut-debt` as an optional core gate under `vibe check`:** Preserves the 3-command CLI surface, emits `file:line` findings using standard `0`/`1`/`2` exit codes, and stays language-agnostic across comment styles.
- **Option B -- Add a separate `vibe debt` top-level command:** Makes ad-hoc reporting explicit, but spends a top-level verb slot and fragments output across commands.

Preference: **Option A**.

## Promotion Criteria

- Dogfooding v0.1 (`0e8b09f`) shows recurring deferred shortcuts losing track of their upgrade triggers.
- Move this RFC to `docs/rfcs/promoted/` and write `docs/specs/features/gates/shortcut-debt.md` with `good`/`bad` fixtures (including `no-trigger` detection and warning vs blocking policy).
