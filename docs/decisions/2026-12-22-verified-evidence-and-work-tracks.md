# ADR: Verified Evidence Recording and Two-Track Work Ledgers

- **Status:** Accepted
- **Date:** 2026-12-22
- **Promoted RFCs:** [Task & Fix Evidence Ledger](../rfcs/promoted/2026-12-16-task-done-ledger.md), [Audit & Fix Triage Ledger](../rfcs/promoted/2026-12-22-audit-and-fix-triage-ledger.md)

## Context

In v0.1, `vibe doctor --work` verifies `Plan-SHA` and `git cat-file -e` for committed work items, but `Result: pass` and `Checks:` lines in `runs/*.md` remain hand-typed by agents. Likewise, standalone bugs and whole-repo audits do not fit cleanly inside feature-slice `plan.md` files, and review/audit findings have no structured triage ledger preventing silent omission.

## Decision

1. Keep the CLI surface at 3 top-level verbs (`init`, `check`, `doctor`), keep `dependencies = []` (Python `>= 3.11` stdlib only), and keep the 4 one-way `tach.toml` packages (`vibe.core`, `vibe.assets`, `vibe.gates`, `vibe.cli`).
2. Add `--record <work-dir>` and `--expect-fail` to `vibe check` so the CLI produces tamper-evident logs and JSON evidence records under `<work-dir>/evidence/` (`schema_version = 1`, `kind` in `green` / `red` / `fail`, `recorded_exit_code`, `output_sha256`, `content_sha256`, `git_head`, and boundary-safe path sanitization).
3. Split `.vibe/work/` into two tracks:
   - `build/<release>/<work-id>/` for planned feature slices (`plan.md`, `runs/*.md`, `evidence/`).
   - `debug/<YYYY-MM-DD-slug>/` for standalone bugs and whole-repo audits (`findings.tsv`, `runs/*.md`, `evidence/`).
   Maintain backwards compatibility with legacy `.vibe/work/<release>/<work-id>/` directories (such as `v0-1/*`).
4. Require explicit `fixed`, `deferred`, or `rejected` triage for review/audit rows in `findings.tsv` (escaping spreadsheet formula prefixes `[=+\-@]` with a leading `'`) and validate evidence integrity plus `content_sha256` freshness in `vibe doctor --work`.
5. Enforce strict filesystem safety: `<work-dir>` must resolve inside `<repo>/.vibe/work/`, refuse symlinks/junctions/hardlinks, and never write under `.git/`.

## Consequences

- Feature completions and bug fixes are backed by machine-executed logs and hashes rather than hand-typed summaries, while preserving the 3-command CLI and zero-dependency core.
- Standalone bugs and audits gain a dedicated `debug/` workflow without feature `plan.md` ceremony or merge conflicts (`.vibe/work/` remains gitignored).
- Slight additional complexity in `vibe.core` (`evidence.py`, `work.py`) and one new `tach.toml` interface update; mitigated by strict `good`/`bad`/`error` unit and E2E tests.
- Phase 2 brownfield attachment (`vibe init --local`) remains decoupled and deferred so v0.1.1 ships focused greenfield value cleanly.
