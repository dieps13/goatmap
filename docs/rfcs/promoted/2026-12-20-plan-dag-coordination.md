# RFC: File-Based Multi-Slice DAG Coordination (`Depends-On` / `Owns`)

- **Date:** 2026-12-20
- **TL;DR:** Extend immutable `plan.md` headers with optional static `Depends-On` and `Owns` fields so `vibe doctor --work` classifies `READY` vs `BLOCKED`, detects cycles and file-ownership overlaps, and renders Mermaid DAG views without turning Vibe into an LLM orchestrator.

## Problem / Trigger

Native agent swarms (Claude Code, Antigravity, Codex, Cursor) already handle worker messaging and parallel code generation, and v0.1 (`0ed1857`) shipped `vibe doctor --work` to derive `PENDING`, `IN_PROGRESS`, `STALE`, or `DONE` from immutable `plan.md` files and 7-line `runs/*.md` headers. However, when multiple slices are planned ahead of time, nothing mechanically enforces execution order (`Depends-On`) or checks that concurrent slices edit disjoint files (`Owns`), risking merge conflicts and premature fan-out.

Worktree isolation helpers are tracked separately in `2026-12-16-conditional-worktree-guard.md`.

## Options & Trade-offs

- **Option A -- Add optional static `Depends-On` and `Owns` headers checked by `vibe doctor --work`:** No mutable status line is added to `plan.md`, and Vibe stays a deterministic file inspector (never an LLM orchestrator). `vibe doctor --work` splits `PENDING` into `BLOCKED` vs `READY`, fails closed on dependency cycles (`exit 2`), flags overlapping `Owns` globs across concurrent `READY`/`IN_PROGRESS` work (`exit 1`), and can emit a fresh Mermaid DAG directly from `Depends-On` (zero hand-drawn stale diagrams).
- **Option B -- Track dependencies and ownership manually in prose or a central table:** Zero parser code, but creates merge hotspots across concurrent slices and drifts silently.

Preference: **Option A**.

## Promotion Criteria

- Dogfood parallel multi-slice execution on a release outside v0.1 (v0.1 Slices 2-4 proved manual coordination with `docs/rules/swarm.md`).
- Confirm `Depends-On`/`Owns` removes real fan-out friction; move this RFC to `docs/rfcs/promoted/` and publish an ADR + updated `cli-contract.md` spec without adding a top-level CLI verb.
