# RFC: Zero-Search Codebase Symbol Map (`vibe map`)

- **Date:** 2026-12-16
- **TL;DR:** Add a compact `<= 2 KB` directory-to-symbols map command so coding agents rediscover existing helpers without burning search turns.

## Problem / Trigger

Coding agents frequently burn multiple grep/read turns rediscovering helpers and exports that already exist (`ponytail-map.js` solved this with a `<= 2 KB` directory-to-symbols summary). v0.1 kept the CLI lean at 3 commands (`init`, `check`, `doctor`), deferring `map`.

## Options & Trade-offs

- **Option A -- Add `vibe map` as the 4th top-level command:** Uses stdlib extension-based regex tables (language-agnostic, no stack plugins per ADR `2026-12-20`), respects `.gitignore` and symlinks, and caps output at `<= 2 KB`. Keeps CLI under the `<= 5` verb budget while making the map easy for agents and hooks to invoke.
- **Option B -- Keep map as a `vibe check` flag or separate script:** Avoids adding a 4th verb, but mixes read-only discovery with pass/fail verification gates.

Preference: **Option A**.

## Promotion Criteria

- Dogfooding v0.1 (`0e8b09f`) on a multi-module repo shows agents repeatedly burning turns rediscovering existing helpers.
- Move this RFC to `docs/rfcs/promoted/` and publish an ADR + `docs/specs/features/` spec with `good`/`bad` fixtures and extension/regex tables.
