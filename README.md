# Vibe

Deterministic, context-first agent harness CLI: attaches cleanly to any repository to manage context routing, file/git guardrails, and language-agnostic verification commands.

> Status: `v0.1.0` private development (Slices 0-2 complete; next: Slice 3). `vibe` is the private CLI/repo name; `CLI_NAME` is centralized so public packaging can be finalized before open-sourcing.

## Core Design

- **Context-first & agent-agnostic:** Works with any coding agent via `AGENTS.md` (managed fence with embedded Harness Flow), shell CLI (`vibe init`, `vibe check`, `vibe doctor`), and Git hooks/CI.
- **Plug-in & adapt:** Default `vibe init` scaffolds only Vibe's own footprint (`.vibe/`, `vibe.toml`, managed `AGENTS.md` block, `.githooks/pre-commit`); optional `--with-docs` scaffolds starter `RULES.md` and `docs/{decisions,specs,rfcs}/`, and `[paths]` adapts `doc-check` to existing layouts.
- **Language-agnostic:** No stack plugins in Vibe; language intelligence stays with Skills, LSP, and MCP while any repo declares its own fast/full checks under `[commands]` in `vibe.toml`.
- **Zero runtime dependencies in core:** Pure Python `>= 3.11` stdlib.

## Local Development Setup

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"
.venv\Scripts\ruff.exe check .
.venv\Scripts\pyright.exe
.venv\Scripts\tach.exe check
.venv\Scripts\pytest.exe -q
```

## Governance

- Agent instructions: [AGENTS.md](AGENTS.md)
- Mandatory rules: [RULES.md](RULES.md)
- Architecture decisions: [2026-12-16 Initial ADR](docs/decisions/2026-12-16-v0-1-architecture-and-boundaries.md), [2026-12-20 Context-First Adapter ADR](docs/decisions/2026-12-20-context-first-adapter-architecture.md)
- Active release spec: [docs/specs/releases/v0-1.md](docs/specs/releases/v0-1.md)
