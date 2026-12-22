# RFC: Git-Backed Spec Freshness Markers

- **Date:** 2026-12-22
- **TL;DR:** Detect stale specs via `<!-- enforced: path::symbol -->` git checks returning five truthful states (`FRESH`, `STALE`, `ORPHANED`, `UNVERIFIED`, `UNKNOWN`).

## Problem / Trigger

Static link checks in `doc-check` confirm that paths exist, not that code still matches the contract (`affaan-ecc/scripts/ci/check-spec-freshness.js`). After refactors, specs drift silently without any signal linking them to the symbols that enforce them.

## Options & Trade-offs

- **Option A -- Opt-in freshness marker check in `doc-check` or `.vibe/checks/`:** Strip fenced/inline code before reading `<!-- enforced: path::symbol -->` and `Last verified: YYYY-MM-DD`, emitting five truthful states (`FRESH`, `STALE`, `ORPHANED`, `UNVERIFIED`, `UNKNOWN`, treating shallow clones and uncommitted targets as `UNVERIFIED`, never falsely `STALE`). Zero runtime dependencies and opt-in per spec.
- **Option B -- Rely solely on human review and static `doc-check` links:** Zero marker maintenance, but stale spec claims accumulate invisibly across refactors.

Preference: **Option A**.

## Promotion Criteria

- Dogfooding on a multi-module repo shows specs drifting away from implementation after refactors.
- Move this RFC to `docs/rfcs/promoted/` and publish an ADR + SPEC defining exact marker grammar and shallow-clone handling with `good`/`bad` fixtures.
