# RFC: Pre-Public Package and CLI Rebrand

- **Date:** 2026-12-16
- **TL;DR:** Finalize a collision-free public PyPI package and CLI name before open-sourcing Vibe.

## Problem / Trigger

Private codename `vibe` collides with Mistral AI's `mistral-vibe` CLI (`vibe` on `PATH`) and PyPI `vibe`. Before publishing publicly, both the PyPI distribution name (`vibe-harness`) and CLI binary need a collision-free identity (enabled via centralized `CLI_NAME` in `src/vibe/__init__.py`).

Note: The original bundled multi-stack plugin proposal was superseded by [Context-First Plug-In & Adapt Architecture](../../decisions/2026-12-20-context-first-adapter-architecture.md) and dropped from this RFC.

## Options & Trade-offs

- **Option A -- Rebrand both package and CLI cleanly** using verified AI-free names checked during research (for example: `onaxis`, `barlock`, `trivet`, `taut`, `ebb`, `brook`, `tendon`). Permanently removes `PATH`/PyPI collision at the cost of a one-time rename before launch.
- **Option B -- Keep `vibe` private locally** and use a shell alias (`Set-Alias vibe <public-cli>`) after rebranding the public release. Keeps local muscle memory but adds alias drift.

## Promotion Criteria

- `vibe` v0.1 (`0e8b09f`) works cleanly on independent repositories (including at least one non-Python repo configured via `[commands]`).
- Final name availability is re-verified on PyPI, GitHub, and `PATH` right before opening the repository; record the decision in an ADR.
