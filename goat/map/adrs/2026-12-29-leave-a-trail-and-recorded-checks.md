# ADR: Leave a Trail Philosophy, Recorded Checks, and Ancestry Guard

- **Date:** 2026-12-29
- **Status:** Accepted
- **Related Specs:** `goat/map/specs/features/core/cli-contract.md`, `goat/map/specs/features/core/tracks-status.md`

## Context

Manual `runs/*.md` summaries let agents self-report `Result: pass`, miss follow-up commits, or paste unrelated commit SHAs. At the same time, routine feature specs drifted from `build_parser()` because `03_cli_docs_and_hooks.py` only checked a fixed 8-file list. Users also needed a concise statement of Goatmap's core philosophy ("agent leaves a trail") and clear recording boundaries between `rfcs/`, `adrs/`, `specs/`/`briefs/`, and `tracks/`.

## Decision

1. **Formalize the "Leave a Trail" recording contract:**
   - `rfcs/` stores unapproved or deferred ideas (`open/`) and rejected ideas (`rejected/`). `rfcs/threads/` is opt-in: record only when the user asks or confirms a one-line prompt after a deep open session (never dump routine Q&A). Skip `rfcs/` when a choice is approved immediately.
   - `adrs/` records context, decision, and consequences; multi-option comparisons are optional.
   - `specs/` or `briefs/` hold active normative contracts; `tracks/` holds execution plans and machine-recorded verification receipts.
   - Gate 1 declares `Trail: RFC [...] | ADR [...] | Spec/Brief [...] | Track [...]` so the agent updates approved artifacts automatically before coding.
2. **Add `baa check --record <track>/<id>` (plus `--actor <name>`):**
   - Requires a full `baa check` (rejects `--fast` and `--only` with exit `2`) targeting an existing plan track with `plan.md`.
   - Writes an append-only `runs/<YYYY-MM-DD>_<HHMMSS>_<actor>.md` (`<= 50` lines, pure ASCII, LF) containing the computed `Plan-SHA`, real `Result` (`pass`/`fail`), check table, and `Commit: <HEAD>` only when `exit_code == 0` and `dirty == 0` (otherwise `Commit: -`, keeping the item `IN_PROGRESS` until re-recorded on a clean commit).
3. **Require Git ancestry for closed tracks (`tracks.py`):**
   - On non-shallow git repositories, verify `git merge-base --is-ancestor <sha> HEAD` in addition to `cat-file -e` before deriving `DONE`.
4. **Expand CLI drift checks (`goat/gear/03_cli_docs_and_hooks.py`):**
   - Scan every non-template Markdown file under `goat/map/specs/features/core/`, plus `skills/goat-trail/SKILL.md` and `skills/goat-trail/references/commands.md`.

## Consequences

- Agents no longer self-report `Plan-SHA` or `Result: pass`; receipts reflect actual full check runs.
- Unrelated or side-branch commit SHAs cannot close a track as `DONE` on full clones (shallow clones skip ancestry checks gracefully).
- Core specs and skill CLI docs stay automatically verified against `build_parser()`.
- `README.md`, `TRAIL.md`, `LEGEND.md`, ADR templates, and `skills/goat-trail/` document the exact trail workflow within existing line budgets, without modifying `AGENTS.md`, `goat/LAWS.md`, `tach.toml`, or `pyproject.toml`.
