# Vibe

Deterministic agent-first harness CLI: connects coding-agent speed to clean software architecture through mechanical gates instead of long prose rules.

> Status: `v0.1.0` private development (Slice 0 — Bootstrap & Constitution). `vibe` is the private CLI/repo name; `CLI_NAME` is centralized so public packaging can be finalized before open-sourcing.

## Core Design

- **Agent-agnostic:** Works with any coding agent via `AGENTS.md`, shell CLI (`vibe check`), and Git hooks/CI.
- **Stack-pluggable:** Zero language assumptions in core; stack packs attach linters, typecheckers, tests, and module-boundary checks (Python v0.1 wraps `ruff`, `pyright`, `pytest`, and `tach`).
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
- Architecture decisions: [docs/decisions/2026-12-16-v0-1-architecture-and-boundaries.md](docs/decisions/2026-12-16-v0-1-architecture-and-boundaries.md)
- Active release spec: [docs/specs/releases/v0-1.md](docs/specs/releases/v0-1.md)
