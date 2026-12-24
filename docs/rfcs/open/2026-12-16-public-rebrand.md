# RFC: Optional Pre-PyPI Package and CLI Rebrand

- **Date:** 2026-12-16
- **TL;DR:** Optionally finalize a collision-free PyPI package and CLI name if publishing to PyPI where `vibe` collides with `mistral-vibe`.

## Problem / Trigger

The repository is public on GitHub under `vibe` (see [Initial Architecture](../../decisions/2026-12-16-v0-1-architecture-and-boundaries.md)), but the CLI name `vibe` collides on `PATH` with Mistral AI's `mistral-vibe` CLI and on PyPI with `vibe`. If publishing a public PyPI package, both the distribution name (`vibe-harness`) and CLI binary may benefit from a collision-free identity (enabled via centralized `CLI_NAME` in `src/vibe/__init__.py`).

Note: The original bundled multi-stack plugin proposal was superseded by [Context-First Plug-In & Adapt Architecture](../../decisions/2026-12-20-context-first-adapter-architecture.md) and dropped from this RFC.

## Options & Trade-offs

- **Option A -- Rebrand both package and CLI cleanly** using verified AI-free names checked during research (for example: `onaxis`, `barlock`, `trivet`, `taut`, `ebb`, `brook`, `tendon`). Permanently removes `PATH`/PyPI collision at the cost of a one-time rename before PyPI publication.
- **Option B -- Keep the CLI name `vibe` for GitHub users** and use a shell alias (`Set-Alias vibe <public-cli>`) only if a separate PyPI package name is chosen later. Keeps muscle memory but adds alias drift.

## Promotion Criteria

- `vibe` v0.1 (`0e8b09f`) works cleanly on independent repositories (including at least one non-Python repo configured via `[commands]`).
- Final name availability is re-verified on PyPI, GitHub, and `PATH` before publishing to PyPI; record the decision in an ADR.
