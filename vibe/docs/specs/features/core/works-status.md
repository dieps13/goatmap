# Feature Spec: Works and Status (`vibe status`)

- **ADR:** [v2 Markdown Context OS and Minimal 3-Command CLI](../../../adrs/2026-12-24-v2-markdown-context-os-and-minimal-cli.md)
- **Standards:** [testing.md](../../../stds/testing.md)

## Contract

`vibe/works/` stores append-only execution records across two tracks:

- **Build track (`vibe/works/build/<work-id>/`):** Contains immutable `plan.md` (optional `Depends-On:`) and append-only `runs/*.md` (`Plan-SHA`, `Result`, `Actor`, `Commit`).
- **Debug track (`vibe/works/debug/<work-id>/`):** Contains `issue.md` and append-only `notes/*.md` (`Type` in `repro`, `hypothesis`, `fix`, `verified`, `wontfix`; optional `Commit`, `Actor`).
- **No hand-written status:** `plan.md` and `issue.md` MUST omit any `Status:` metadata line; status is always derived from files and git.

Derived states:

- Build: `READY`, `BLOCKED` (waiting on `Depends-On`), `IN_PROGRESS`, `STALE` (`Plan-SHA` mismatch), `DONE` (`Result: pass` plus existing git commit), `ERROR` (missing `plan.md`, `Status:` line, cycle, unknown `Depends-On`, or invalid `Result`).
- Debug: `OPEN`, `INVESTIGATING`, `DONE` (`wontfix`, or `verified` with valid/omitted commit), `ERROR` (missing `issue.md`, `Status:` line, or invalid `Type`).

`vibe status` is strictly read-only: it checks `config`, `core-docs`, `hooks`, `tmp-guard` (`prune=False`), `works`, and git summary (branch, dirty count, recent commits). By default it hides `DONE` items (`--all` shows all). `--map` attaches a compact deterministic codebase symbol map.

## Acceptance Criteria

- Valid build and debug items derive exact expected states; `DONE` items are hidden unless `--all` is passed.
- `STALE` items fail with exit `1`; `ERROR` items return exit `2`.
- `vibe status` never mutates files, deletes expired `vibe/tmp/` entries, or writes git state.
- `--map` emits deterministic symbol summaries; `--json` emits valid ASCII JSON matching the exit code.
