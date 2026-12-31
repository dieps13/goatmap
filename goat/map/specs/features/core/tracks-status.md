# Feature Spec: Works and Status (`baa status`)

- **ADR:** [Multi-Member and Multi-Agent Concurrency Hardening](../../../adrs/2026-12-30-multi-member-and-agent-concurrency.md), [Pure Plugin-First Distribution and Composable Capabilities Config](../../../adrs/2026-12-30-pure-plugin-and-capabilities-config.md), [Rename Log-Track `notes/` to `steps/`](../../../adrs/2026-12-29-rename-log-track-steps.md), [Leave a Trail and Recorded Checks](../../../adrs/2026-12-29-leave-a-trail-and-recorded-checks.md)
- **Standards:** [testing.md](../../../../craft/testing.md)

## Contract

`goat/tracks/` stores append-only execution records powered by two generic track engines whose defaults derive from `[capabilities]` (and can be overridden under `[tracks]` in `goat/config.toml`):

- **Default `[tracks]` derived from `[capabilities]`:**
  - `plan_tracks`: includes `build` when `specs = true`; includes `lab` and `deliver` when `briefs = true` (empty when both are `false`).
  - `log_tracks`: includes `survey` when `literature = true`; always includes `debug`.
  - `lab_tracks`: subset of `plan_tracks` using hypothesis/experiment outcome semantics (includes `lab` when `briefs = true`).
  - Cross-track `Depends-On:`: `plan_tracks` may depend on both `plan_tracks` and `log_tracks` (for example `survey/<id>` or `debug/<id>`); dependent items stay `BLOCKED` until the target reaches `DONE`.
- **Plan-driven tracks (`build`, `deliver`):** Immutable `plan.md` (optional `Depends-On:`, optional `Owns:`) and append-only `runs/*.md` (`Plan-SHA`, `Result` in `pass`/`fail`/`partial`, `Actor`, optional `Commit`).
- **Lab tracks (`lab`):** Immutable `plan.md` (optional `Depends-On:`, optional `Owns:`) and append-only `runs/*.md` accepting `Outcome` (or `Result`) in `confirmed`, `disproved`, or `inconclusive` (plus `Plan-SHA`, `Actor`, optional `Commit`). Both `confirmed` and `disproved` close as `DONE` when backed by recorded evidence/commit so verified dead ends are preserved and not repeated.
- **Log-driven tracks (`debug`, `survey`):**
  - `debug`: `issue.md` (optional `Owns:`) + append-only `steps/*.md` (`Type` in `repro`, `hypothesis`, `fix`, `verified`, `wontfix`; optional `Commit`, `Actor`).
  - `survey`: `topic.md` (queries, sources, inclusion/exclusion criteria, optional `Owns:`) + append-only `steps/*.md` (`Type` in `search`, `screen`, `extract`, `complete`; optional `Commit`, `Actor`).
- **No hand-written status:** `plan.md`, `issue.md`, and `topic.md` MUST omit any `Status:` metadata line; status is always derived from files and git.
- **Cross-OS `Plan-SHA`:** `Plan-SHA` normalizes `\r\n` and `\r` line endings to `\n` before hashing UTF-8 text so Windows CRLF and POSIX LF checkouts agree.
- **Optional `Owns:` and concurrency check:** Track items may declare comma-separated relative paths or globs in `Owns:` (rejecting absolute paths, drive-relative paths, or `..` segments as `ERROR`; `/**/` matches zero or more subdirectories). Concurrent active items (neither `DONE` nor `ERROR`, and not transitively ordered by `Depends-On:`) with overlapping `Owns:` patterns fail `tracks-health` and `baa status` with rule `track-ownership-overlap` (exit `1`). Setting `[tracks].require_owns = true` additionally fails any active item missing `Owns:` with rule `track-missing-owns` (exit `1`) and checks git-changed/untracked paths (outside `goat/tracks/`, `goat/camp/`, and atomic `.*.tmp` files) against the governing tracks (`touched_tracks` when present, else active open tracks), failing out-of-scope edits (and `> 2` changed files with no active/touched track) with rule `track-owns-violation` (exit `1`, honoring `--base`/`GOAT_BASE_REF` in both `--fast` and full checks). Case-insensitive colliding item IDs inside the same track derive `ERROR`.

Derived states:

- Plan-driven (`build`, `deliver`, `lab`): `READY`, `BLOCKED` (waiting on `Depends-On`), `IN_PROGRESS`, `STALE` (`Plan-SHA` mismatch), `DONE` (`Result: pass` with existing hex git commit satisfying `[git].commit_check`, or lab `Outcome: confirmed`/`disproved` with valid or omitted commit), `ERROR` (missing `plan.md`, `Status:` line, invalid `Owns:`, cycle, unknown `Depends-On`, or invalid `Outcome` or `Result`).
- Log-driven (`debug`, `survey`): `OPEN`, `INVESTIGATING`, `DONE` (`wontfix`, `verified`, or `complete` with valid/omitted hex commit satisfying `[git].commit_check`), `ERROR` (missing `issue.md`/`topic.md`, `Status:` line, invalid `Owns:`, or invalid `Type`).
- Commit policy (`[git].commit_check`, default `"ancestor"`): `"ancestor"` requires commit existence and reachability from `HEAD` on full clones (or existence / cleanly committed receipt in `HEAD` on shallow clones). Opt-in `"tracked"` accepts `DONE` when ancestry holds or when the receipt/step file is committed cleanly in `HEAD` (supporting squash/rebase merges). Symbolic refs (`HEAD`, `main`, etc.) are always rejected.
- Machine-recorded receipts (`baa check --record <track>/<id> [--actor <name>]`): full checks only; computes LF-normalized `Plan-SHA`, resolves actor from `--actor`, then `GOAT_ACTOR`, then slugified `git config user.name`, then `"agent"`, writes append-only `runs/<YYYY-MM-DD>_<HHMMSS>_<ffffff>_<actor>.md` via exclusive creation (`O_CREAT | O_EXCL`, appending zero-padded `_0001`, `_0002`, ... on collision) with actual gate results, and sets `Commit: <HEAD>` only when exit code is `0` and `dirty == 0` (otherwise `Commit: -`).

`baa status` is strictly read-only: it reports enabled `capabilities` (or `none`), checks `config`, `core-docs`, `hooks` (returning `pass` when `.githooks/pre-commit` is absent, and `skip` with `hooks-not-configured` only when `.githooks/pre-commit` exists without `core.hooksPath=.githooks`), `camp-guard` (`prune=False`), `tracks` (including `track-ownership-overlap`), and git summary (branch, dirty count, recent commits, and linked `worktrees` -- shown in text when `> 1` worktree exists and always included in `--json`). By default it hides `DONE` items (`--all` shows all). `--map` attaches a compact deterministic codebase symbol map.

## Acceptance Criteria

- Valid `build`, `debug`, `survey`, `lab`, and `deliver` items derive exact expected states; `DONE` items are hidden unless `--all` is passed.
- `lab` runs accept `confirmed`, `disproved`, and `inconclusive`, closing `confirmed` and `disproved` as `DONE` with valid commit/evidence while keeping `inconclusive` active.
- `survey` items accept `topic.md` and `search`, `screen`, `extract`, `complete` step types.
- `baa status` displays enabled `capabilities` (no `profile`/`mode`/`reviewer` labels) in both text and `--json` output.
- `baa status` reports `hooks` as `pass` when `.githooks/pre-commit` is absent and emits `hooks-not-configured` only when `.githooks/pre-commit` exists without `core.hooksPath=.githooks`.
- `STALE` items fail with exit `1`; `ERROR` items return exit `2` in `baa status`.
- `tracks-health` runs inside both `baa check --fast` and full `baa check`, failing with exit `1` on `STALE` (`track-stale`), `ERROR` (`track-error`), overlapping active `Owns:` (`track-ownership-overlap`), or active items missing `Owns:` (`track-missing-owns`) and out-of-scope changed paths (`track-owns-violation`, honoring `--base`) when `[tracks].require_owns = true`.
- Optional `packs/checks/work_item_guard.py` (installed in `goat/gear/04_work_item_guard.py`) honors `GOAT_BASE_REF` and `[git].commit_check`, fails full `baa check` when `> 2` changed/untracked files under `src/` or `skills/` have no track edits and no active open track, and scopes `Owns:` enforcement to `touched_tracks` when present (else `open_tracks`), failing even 1-2 file edits under `src/` or `skills/` outside those governing tracks' `Owns:` patterns when all governing tracks declare `Owns:`.
- CRLF and LF `plan.md` files with identical normalized text yield identical `Plan-SHA` digests.
- Concurrent `baa check --record` calls never overwrite an existing receipt file and sort chronologically across actors and collisions.
- Case-insensitive colliding track item IDs in the same track derive `ERROR`.
- `baa status` reports linked `worktrees` (including `current`, `locked`, and `prunable` flags) in `--json` (and text with concise tags when `> 1`), never mutates files, deletes expired `goat/camp/` entries, or writes git state.
- `--map` emits deterministic symbol summaries; `--json` emits valid ASCII JSON matching the exit code.
