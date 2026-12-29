# Feature Spec: Works and Status (`baa status`)

- **ADR:** [v0.3 Profiles and Control Modes](../../../adrs/2026-12-24-v0-3-profiles-and-control-modes.md), [Rename Log-Track `notes/` to `steps/`](../../../adrs/2026-12-29-rename-log-track-steps.md), [Composable Capabilities and `rnd` Preset](../../../adrs/2026-12-29-composable-capabilities-and-rnd-preset.md)
- **Standards:** [testing.md](../../../../craft/testing.md)

## Contract

`goat/tracks/` stores append-only execution records powered by two generic config-declared track engines configured under `[tracks]` in `goat/config.toml`:

- **`[tracks]` configuration:**
  - `plan_tracks`: plan-driven tracks using immutable `plan.md` + append-only `runs/*.md` (default `prod`: `["build"]`; default `lab`: `["lab", "deliver"]`; default `rnd`: `["build", "lab", "deliver"]`).
  - `log_tracks`: log-driven tracks using `issue.md` or `topic.md` + append-only `steps/*.md` (default `prod`: `["debug"]`; default `lab`/`rnd`: `["survey", "debug"]`).
  - `lab_tracks`: subset of `plan_tracks` using hypothesis/experiment outcome semantics (default `lab`/`rnd`: `["lab"]`).
  - Cross-track `Depends-On:`: `plan_tracks` may depend on both `plan_tracks` and `log_tracks` (for example `survey/<id>` or `debug/<id>`); dependent items stay `BLOCKED` until the target reaches `DONE`.
- **Plan-driven tracks (`build`, `deliver`):** Immutable `plan.md` (optional `Depends-On:`) and append-only `runs/*.md` (`Plan-SHA`, `Result` in `pass`/`fail`/`partial`, `Actor`, optional `Commit`).
- **Lab tracks (`lab`):** Immutable `plan.md` (optional `Depends-On:`) and append-only `runs/*.md` accepting `Outcome` (or `Result`) in `confirmed`, `disproved`, or `inconclusive` (plus `Plan-SHA`, `Actor`, optional `Commit`). Both `confirmed` and `disproved` close as `DONE` when backed by recorded evidence/commit so verified dead ends are preserved and not repeated.
- **Log-driven tracks (`debug`, `survey`):**
  - `debug`: `issue.md` + append-only `steps/*.md` (`Type` in `repro`, `hypothesis`, `fix`, `verified`, `wontfix`; optional `Commit`, `Actor`).
  - `survey`: `topic.md` (queries, sources, inclusion/exclusion criteria) + append-only `steps/*.md` (`Type` in `search`, `screen`, `extract`, `complete`; optional `Commit`, `Actor`).
- **No hand-written status:** `plan.md`, `issue.md`, and `topic.md` MUST omit any `Status:` metadata line; status is always derived from files and git.

Derived states:

- Plan-driven (`build`, `deliver`, `lab`): `READY`, `BLOCKED` (waiting on `Depends-On`), `IN_PROGRESS`, `STALE` (`Plan-SHA` mismatch), `DONE` (`Result: pass` with existing git commit, or lab `Outcome: confirmed`/`disproved` with valid or omitted commit), `ERROR` (missing `plan.md`, `Status:` line, cycle, unknown `Depends-On`, or invalid `Outcome` or `Result`).
- Log-driven (`debug`, `survey`): `OPEN`, `INVESTIGATING`, `DONE` (`wontfix`, `verified`, or `complete` with valid/omitted commit), `ERROR` (missing `issue.md`/`topic.md`, `Status:` line, or invalid `Type`).

`baa status` is strictly read-only: it reports active `profile`, `mode`, and `reviewer`, checks `config`, `core-docs`, `hooks`, `camp-guard` (`prune=False`), `tracks`, and git summary (branch, dirty count, recent commits). By default it hides `DONE` items (`--all` shows all). `--map` attaches a compact deterministic codebase symbol map.

## Acceptance Criteria

- Valid `build`, `debug`, `survey`, `lab`, and `deliver` items derive exact expected states; `DONE` items are hidden unless `--all` is passed.
- `lab` runs accept `confirmed`, `disproved`, and `inconclusive`, closing `confirmed` and `disproved` as `DONE` with valid commit/evidence while keeping `inconclusive` active.
- `survey` items accept `topic.md` and `search`, `screen`, `extract`, `complete` step types.
- `baa status` displays active `profile`, `mode`, and `reviewer` in both text and `--json` output.
- `STALE` items fail with exit `1`; `ERROR` items return exit `2` in `baa status`.
- `tracks-health` runs inside both `baa check --fast` and full `baa check`, failing with exit `1` on `STALE` (`track-stale`) or `ERROR` (`track-error`) items.
- Optional `packs/checks/work_item_guard.py` (installed in `goat/gear/04_work_item_guard.py`) fails full `baa check` when `> 2` changed/untracked files under `src/` or `skills/` have no track edits and no active open track.
- `baa status` never mutates files, deletes expired `goat/camp/` entries, or writes git state.
- `--map` emits deterministic symbol summaries; `--json` emits valid ASCII JSON matching the exit code.
