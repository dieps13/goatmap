# RFC: Exit-0 Gated Task & Fix Evidence Ledger (`vibe check --record`)

- **Date:** 2026-12-16
- **TL;DR:** Add `--record <work-dir>` (and `--expect-fail` for bug reproduction) to `vibe check` so the CLI writes sanitized full logs and SHA-256-verified evidence records for both feature completions and bug fixes, eliminating hand-typed "pass" claims.

## Problem / Trigger

Long-horizon sessions lose verification evidence across context compaction, and large command output crowds agent context windows (`superpowers/task-done` audit finding). Vibe currently checks plan-vs-run headers via `vibe doctor --work`, but agents still type `Result: pass` and `Checks:` lines manually -- meaning neither feature completion nor bug-fix completion has machine-executed proof (for example, all tests passing and a failing reproduction before the fix).

## Options & Trade-offs

- **Option A -- Record machine-verified evidence via `vibe check --record <work-dir>` (plus `--expect-fail` for `debug/` red runs):** Preserves the 3-command CLI (`init`, `check`, `doctor`). The CLI runs gates and configured `[commands]`, saves sanitized full logs under `<work-dir>/evidence/<timestamp>_<pass|fail>.log`, and writes a structured evidence record (`timestamp`, `git_head`, code/diff hash, command, `exit_code`, `output_sha256`). `vibe doctor --work` verifies that the log exists, `output_sha256` matches, `exit_code == 0` for passing proof (non-zero for `--expect-fail`), and the code hash is fresh (marking `STALE` if code changed after verification). Also keeps separate `run` vs `sync --note` (`covers_hash`), provenance-bound red-run proof (`# digest:` verifying `Prove it fails`), boundary-safe machine-path sanitization, create-only self-ignoring `.gitignore` (`*`) never under `.git/`, `-C <dir>`, Git Bash `cygpath -m` normalization, and `[=+\-@]` TSV escaping for append-only decision trails.
- **Option B -- Keep manual `runs/*.md` run summaries verified by `vibe doctor --work`:** Zero extra state/wrapper code, but relies on agent discipline to record exact exit codes and command results.

Preference: **Option A**.

## Promotion Criteria

- Dogfooding confirms the need to replace hand-typed `Result: pass` / `Checks:` lines with machine-verified evidence across both `build/` and `debug/` workflows.
- Move this RFC to `docs/rfcs/promoted/` and publish an ADR + SPEC defining evidence schema, log rotation, secret redaction (never echo raw secrets), `covers_hash` / `output_sha256` verification, boundary-safe path sanitization, and compatibility with `vibe doctor --work`.
