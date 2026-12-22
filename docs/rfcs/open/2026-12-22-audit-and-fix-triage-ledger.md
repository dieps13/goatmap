# RFC: Audit and Fix Triage Ledger (`.vibe/work/debug/`)

- **Date:** 2026-12-22
- **TL;DR:** Split `.vibe/work/` into `build/` (planned features) and `debug/` (standalone bugs and audits), tracking review/audit findings in an append-only `findings.tsv` requiring explicit `fixed`, `deferred`, or `rejected` triage backed by verified evidence.

## Problem / Trigger

Two-Stage Review, 3-Fix Breaker, and Review-to-Permanent-Check currently live only as prose in `AGENTS.md` and `docs/rules/swarm.md`. Standalone bugs and whole-repo audits do not fit neatly into feature-slice `plan.md` files, and findings can be silently dropped, left half-fixed without proof, or re-introduced across turns and agents.

## Options & Trade-offs

- **Option A -- Two-track `.vibe/work/{build,debug}/` layout with append-only `findings.tsv` checked by `vibe doctor --work`:**
  - `.vibe/work/build/<release>/<work-id>/` holds `plan.md`, `runs/*.md`, and `evidence/` for planned feature/slice builds (in-slice review findings are fixed inside the active build item).
  - `.vibe/work/debug/<YYYY-MM-DD-slug>/` holds `findings.tsv`, `runs/*.md`, and `evidence/` for standalone bugs and whole-repo audits without feature `plan.md` ceremony.
  - `vibe doctor --work` stays backwards compatible with legacy `.vibe/work/<release>/<work-id>/` folders (such as `v0-1/*`).
  - Each `findings.tsv` row records `id`, `severity`, `source`, `path:line`, and `summary`, requiring an explicit decision: `fixed` (must link to a valid passing evidence record from `2026-12-16-task-done-ledger.md` plus commit), `deferred` (reason, trigger, owner), or `rejected` (reason). Escapes `[=+\-@]` for TSV safety, fails closed if `HIGH`/`MEDIUM` findings remain untriaged or marked `fixed` without evidence, and flags recurring finding patterns for promotion to `.vibe/checks/*.py`. Keeps the CLI within 3 top-level verbs.
- **Option B -- Keep review findings solely in chat transcripts or ad-hoc run summaries:** Zero extra schema, but findings vanish across compaction and multi-session bugfixes lose traceability.

Preference: **Option A**.

## Promotion Criteria

- Align with `2026-12-16-task-done-ledger.md` on evidence links and dogfood on one real audit-and-fix cycle.
- Move this RFC to `docs/rfcs/promoted/` and publish an ADR + SPEC with `good`/`bad` fixtures (untriaged `HIGH` fails, `fixed` without evidence fails, triaged with valid evidence passes, legacy `v0-1/*` dirs remain readable).
