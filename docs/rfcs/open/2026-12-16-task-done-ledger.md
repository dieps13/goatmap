# RFC: Exit-0 Gated Task Ledger (`task-done`)

- **Date:** 2026-12-16
- **TL;DR:** Wrap verification commands, save full logs under `.vibe/logs/`, print a compact tail, and record task completion on disk only on exit code `0`.

## Problem / Trigger

Long-horizon sessions lose verification evidence across context compaction, and large command output crowds agent context windows (`superpowers/task-done` audit finding). Vibe currently checks plan-vs-run headers via `vibe doctor --work`, but agents still write run summaries manually after running checks.

## Options & Trade-offs

- **Option A -- Add a wrapper flag/subcommand that logs to `.vibe/logs/` and gates ledger writes on exit `0`:** Eliminates false "done" claims and keeps stdout compact while preserving full logs for debugging. Separate `run` (updates `ran_hash` + outcome only) from explicit `sync --note` (updates multi-file `covers_hash` only after a passing run), require provenance-bound red-run proof (`# digest:` verifying `Prove it fails`), sanitize local usernames/temp paths at path-name boundaries in saved output, keep scratch/log dirs self-ignored via create-only `.gitignore` (`*`) and never under `.git/`, accept `-C <dir>`, normalize Git Bash paths with `cygpath -m`, and escape `[=+\-@]` with `'` when logging append-only TSV decision trails.
- **Option B -- Keep manual `runs/*.md` run summaries verified by `vibe doctor --work`:** Zero extra state/wrapper code, but relies on agent discipline to record exact exit codes and command results.

## Promotion Criteria

- Dogfooding reveals recurring context bloat from raw command output or inaccurate self-reported run logs.
- Move this RFC to `docs/rfcs/promoted/` and publish an ADR + SPEC defining log rotation, secret redaction (never echo raw secrets), `covers_hash` / red-run digest verification, boundary-safe path sanitization, and compatibility with `vibe doctor --work`.
