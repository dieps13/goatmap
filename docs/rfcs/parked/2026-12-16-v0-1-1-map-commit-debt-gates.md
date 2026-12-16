# RFC: v0.1.1 Fast-Follow Gates (`map`, `commit-check`, `shortcut-debt`)

- **Date:** 2026-12-16
- **TL;DR:** Add a zero-search `<= 2 KB` codebase symbol map, Conventional Commits gate, and `shortcut:` debt ledger scanner right after v0.1 dogfooding.

## Problem / Trigger

To keep v0.1 lean (4 commands, 5 core gates), three high-ROI stdlib features from our reference audit were deferred:
1. Coding agents burn search turns rediscovering existing helpers (`ponytail-map.js` solved this with a `<= 2 KB` directory-to-symbols map).
2. Commit message discipline needs a deterministic Conventional Commits `commit-msg` hook.
3. Intentional technical debt needs explicit ceiling/upgrade tracking (`shortcut: <limit>, <when to upgrade>` with `no-trigger` rot detection from `ponytail-debt`).

## Options & Trade-offs

- **Option A — Keep CLI at `<= 5` top-level verbs:** Add `vibe map` as the 5th command; expose `commit-check` and `shortcut-debt` as optional core gates under `vibe check` (plus `--commit-msg-file <path>` for `.githooks/commit-msg`).
- **Option B — Add separate `vibe debt` command:** Exceeds the 5-command budget (`init`, `add`, `check`, `doctor`, `map`, `debt`) and fragments reporting.

Preference: **Option A** (preserves the `<= 5` top-level CLI surface invariant).

## Promotion Criteria

- v0.1 completes Slice 6 and passes real dogfooding on at least one Python project.
- Real pain confirms which of the three (`map`, `commit-check`, `shortcut-debt`) pays off first.
- Move this RFC to `docs/rfcs/promoted/` and promote accepted subset into `docs/specs/releases/v0-1-1.md` and per-gate specs under `docs/specs/features/gates/` with `good`/`bad` fixtures and stack-pluggable regex tables for `map`.
