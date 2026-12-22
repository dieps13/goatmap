# RFC: Append-Only Post-Implementation Convergence Audit

- **Date:** 2026-12-22
- **TL;DR:** Add a post-implementation audit treating task checkboxes and run logs as non-evidence, grading current code against specs and appending traceable remediation items when gaps remain.

## Problem / Trigger

Ticked checkboxes and author summaries create false confidence after multi-slice runs (`spec-kit/templates/commands/converge.md`). Vibe needs a repeatable post-implementation audit that checks the actual code against specs/rules without rewriting prior spec or plan history.

## Options & Trade-offs

- **Option A -- Read-only / append-only convergence audit workflow (skill or optional flag):** Audits current code strictly against spec/plan/rules, classifies gaps (`missing`, `partial`, `contradicts`, `unrequested`), leaves files byte-for-byte untouched when converged, and appends traceable remediation items otherwise without mutating prior history.
- **Option B -- Rely on ad-hoc Two-Stage Review prompts alone:** Zero extra tooling/templates, but convergence classifications and non-mutation discipline vary across sessions.

Preference: **Option A**.

## Promotion Criteria

- Dogfooding reveals premature "done" claims or spec/code mismatches surviving slice reviews.
- Move this RFC to `docs/rfcs/promoted/` and publish an ADR + SPEC defining gap categories and non-mutating converged output.
