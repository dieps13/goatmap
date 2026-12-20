# RFC: Multi-Stack Expansion and Pre-Public Rebrand Strategy

- **Date:** 2026-12-16
- **TL;DR:** Define how to add non-Python stack packs (`typescript`, `go`, `rust`) without Python layout bias, and finalize a collision-free public name before open-sourcing.

## Problem / Trigger

1. **Stack bias risk:** v0.1 ships only the `python` stack pack (`src/` + `tests/` + `pyproject.toml` + `tach`). Other ecosystems use distinct native layouts (`go`: `cmd/` + `internal/` + `*_test.go`; `rust`: `crates/` + `Cargo.toml`; `typescript`: `apps/` + `packages/` + `package.json`).
2. **Public `PATH` & PyPI collision:** Private codename `vibe` collides with Mistral AI's `mistral-vibe` CLI (`vibe` in `PATH`) and PyPI `vibe`. Before publishing publicly, both the PyPI distribution name and CLI binary need a collision-free identity (enabled via centralized `CLI_NAME` in `src/vibe/__init__.py`).

## Options & Trade-offs

### Multi-Stack Support
- **Superseded:** Language-specific stack packs and `vibe.plugins` were dropped by [Context-First Plug-In & Adapt Architecture](../../decisions/2026-12-20-context-first-adapter-architecture.md). Any stack (Python, TypeScript, Go, Rust) configures its own commands and guard patterns directly under `[commands]`, `gates.protected_configs`, and `gates.floor_patterns` in `vibe.toml`, while language intelligence stays with LSP, MCP, and Skills.

### Pre-Public Naming
- **Option A — Rebrand both package and CLI cleanly** using verified AI-free names checked during research (e.g., `onaxis`, `barlock`, `trivet`, `taut`, `ebb`, `brook`, `tendon`).
- **Option B — Keep `vibe` private indefinitely** and use a shell alias locally (`Set-Alias vibe <public-cli>`) after rebranding the public release.

## Promotion Criteria

- `vibe` v0.1 works cleanly on real multi-module repositories outside this repository.
- Public name availability is re-verified on PyPI, GitHub, and `PATH` right before opening the repository; record final choice in an ADR.
