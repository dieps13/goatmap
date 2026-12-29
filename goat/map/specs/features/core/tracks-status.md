# Feature Spec: Works and Status (`baa status`)

- **ADR:** [Pure Plugin-First Distribution and Composable Capabilities Config](../../../adrs/2026-12-30-pure-plugin-and-capabilities-config.md), [Rename Log-Track `notes/` to `steps/`](../../../adrs/2026-12-29-rename-log-track-steps.md), [Leave a Trail and Recorded Checks](../../../adrs/2026-12-29-leave-a-trail-and-recorded-checks.md)
- **Standards:** [testing.md](../../../../craft/testing.md)

## Contract

`goat/tracks/` stores append-only execution records powered by two generic track engines whose defaults derive from `[capabilities]` (and can be overridden under `[tracks]` in `goat/config.toml`):

- **Default `[tracks]` derived from `[capabilities]`:**
  - `plan_tracks`: includes `build` when `specs = true`; includes `lab` and `deliver` when `briefs = true` (empty when both are `false`).
  - `log_tracks`: includes `survey` when `literature = true`; always includes `debug`.
  - `lab_tracks`: subset of `plan_tracks` using hypothesis/experiment outcome semantics (includes `lab` when `briefs = true`).
  - Cross-track `Depends-On:`: `plan_tracks` may depend on both `plan_tracks` and `log_tracks` (for example `survey/<id>` or `debug/<id>`); dependent items stay `BLOCKED` until the target reaches `DONE`.
- **Plan-driven tracks (`build`, `deliver`):** Immutable `plan.md` (optional `Depends-On:`) and append-only `runs/*.md` (`Plan-SHA`, `Result` in `pass`/`fail`/`partial`, `Actor`, optional `Commit`).
- **Lab tracks (`lab`):** Immutable `plan.md` (optional `Depends-On:`) and append-only `runs/*.md` accepting `Outcome` (or `Result`) in `confirmed`, `disproved`, or `inconclusive` (plus `Plan-SHA`, `Actor`, optional `Commit`). Both `confirmed` and `disproved` close as `DONE` when backed by recorded evidence/commit so verified dead ends are preserved and not repeated.
- **Log-driven tracks (`debug`, `survey`):**
  - `debug`: `issue.md` + append-only `steps/*.md` (`Type` in `repro`, `hypothesis`, `fix`, `verified`, `wontfix`; optional `Commit`, `Actor`).
  - `survey`: `topic.md` (queries, sources, inclusion/exclusion criteria) + append-only `steps/*.md` (`Type` in `search`, `screen`, `extract`, `complete`; optional `Commit`, `Actor`).
- **No hand-written status:** `plan.md`, `issue.md`, and `topic.md` MUST omit any `Status:` metadata line; status is always derived from files and git.

Derived states:

- Plan-driven (`build`, `deliver`, `lab`): `READY`, `BLOCKED` (waiting on `Depends-On`), `IN_PROGRESS`, `STALE` (`Plan-SHA` mismatch), `DONE` (`Result: pass` with existing git commit reachable from `HEAD` on non-shallow clones, or lab `Outcome: confirmed`/`disproved` with valid or omitted commit), `ERROR` (missing `plan.md`, `Status:` line, cycle, unknown `Depends-On`, or invalid `Outcome` or `Result`).
- Log-driven (`debug`, `survey`): `OPEN`, `INVESTIGATING`, `DONE` (`wontfix`, `verified`, or `complete` with valid/omitted commit reachable from `HEAD` on non-shallow clones), `ERROR` (missing `issue.md`/`topic.md`, `Status:` line, or invalid `Type`).
- Machine-recorded receipts (`baa check --record <track>/<id> [--actor <name>]`): full checks only; computes `Plan-SHA`, writes append-only `runs/<YYYY-MM-DD>_<HHMMSS>_<actor>.md` with actual gate results, and sets `Commit: <HEAD>` only when exit code is `0` and `dirty == 0` (otherwise `Commit: -`).

`baa status` is strictly read-only: it reports enabled `capabilities` (or `none`), checks `config`, `core-docs`, `hooks` (returning `pass` when `.githooks/pre-commit` is absent, and `skip` with `hooks-not-configured` only when `.githooks/pre-commit` exists without `core.hooksPath=.githooks`), `camp-guard` (`prune=False`), `tracks`, and git summary (branch, dirty count, recent commits). By default it hides `DONE` items (`--all` shows all). `--map` attaches a compact deterministic codebase symbol map.

## Acceptance Criteria

- Valid `build`, `debug`, `survey`, `lab`, and `deliver` items derive exact expected states; `DONE` items are hidden unless `--all` is passed.
- `lab` runs accept `confirmed`, `disproved`, and `inconclusive`, closing `confirmed` and `disproved` as `DONE` with valid commit/evidence while keeping `inconclusive` active.
- `survey` items accept `topic.md` and `search`, `screen`, `extract`, `complete` step types.
- `baa status` displays enabled `capabilities` (no `profile`/`mode`/`reviewer` labels) in both text and `--json` output.
- `baa status` reports `hooks` as `pass` when `.githooks/pre-commit` is absent and emits `hooks-not-configured` only when `.githooks/pre-commit` exists without `core.hooksPath=.githooks`.
- `STALE` items fail with exit `1`; `ERROR` items return exit `2` in `baa status`.
- `tracks-health` runs inside both `baa check --fast` and full `baa check`, failing with exit `1` on `STALE` (`track-stale`) or `ERROR` (`track-error`) items.
- Optional `packs/checks/work_item_guard.py` (installed in `goat/gear/04_work_item_guard.py`) fails full `baa check` when `> 2` changed/untracked files under `src/` or `skills/` have no track edits and no active open track.
- `baa status` never mutates files, deletes expired `goat/camp/` entries, or writes git state.
- `--map` emits deterministic symbol summaries; `--json` emits valid ASCII JSON matching the exit code.
