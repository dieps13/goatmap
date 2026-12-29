# ADR: Rename Log-Track Entry Directory from `notes/` to `steps/`

- **Status:** Accepted
- **Date:** 2026-12-29
- **Supersedes:** [v0.3 Profiles and Control Modes](2026-12-24-v0-3-profiles-and-control-modes.md) (log-track `notes/` subdirectory name only; replaces `notes/` with `steps/`)

## Context

Plan-driven tracks pair `plan.md` with append-only `runs/*.md`, while log-driven tracks (`debug`, `survey`, and custom `[tracks].log_tracks`) paired `issue.md` or `topic.md` with `notes/*.md`. The generic name `notes/` collided conceptually with literature finding notes, brainstorm notes, and study background notes.

## Decision

1. Rename the log-track entry subdirectory from `notes/` to `steps/` across `src/goatmap/core/tracks.py`, scaffold templates, `packs/checks/work_item_guard.py`, `goat/gear/04_work_item_guard.py`, feature specs, and self-hosted docs (`goat/TRAIL.md`, `goat/LEGEND.md`).
2. Perform a clean cutover without legacy `notes/` fallback: items containing only `notes/*.md` (and no `steps/`) derive `OPEN` with detail `no steps yet`.
3. Keep all step `Type` values unchanged (`repro`, `hypothesis`, `fix`, `verified`, `wontfix`, `search`, `screen`, `extract`, `complete`) and keep unrelated prose references (such as literature finding notes) unchanged.
4. Migrate existing repository debug tracks under `goat/tracks/debug/` from `notes/` to `steps/` via `git mv` while leaving older ADRs, promoted RFCs, and release specs untouched as append-only history.

## Consequences

- Track structure is now symmetric: `plan.md` + `runs/` for plan-driven tracks, and `issue.md` or `topic.md` + `steps/` for log-driven tracks.
- Breaking change for existing repositories using `log_tracks` (`debug`, `survey`): rename `notes/` to `steps/` inside each track item folder when upgrading.
