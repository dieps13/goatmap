# ADR: v0.1 Zero-Dependency Core Architecture and Tach Boundaries

- **Status:** Accepted
- **Date:** 2026-12-16

## Context

Vibe is a deterministic, agent-agnostic, stack-pluggable harness CLI built to prevent vibecode architecture erosion while remaining portable across Windows and Unix coding-agent environments.

## Decision

1. Keep `vibe` v0.1 core at zero external runtime dependencies using Python `>= 3.11` stdlib (`argparse`, `tomllib`, `pathlib`, `hashlib`, `json`, `re`, `subprocess`).
2. Enforce one-way module boundaries via `tach.toml`: `vibe.core` has zero internal dependencies; `vibe.gates` and `vibe.plugins` depend only on `vibe.core`; `vibe.cli` orchestrates all three.
3. Limit v0.1 CLI surface to 4 commands (`init`, `add`, `check`, `doctor`), 5 deterministic core gates (`doc-check`, `safety-scan`, `floor-guard`, `config-protection`, `custom-checks`), and 1 declarative stack plugin (`python` wrapping `ruff`, `pyright`, `pytest`, `tach`).
4. Build incrementally across 7 vertical slices with a Human Review Gate after each slice and self-hosting `vibe check` starting at Slice 3.
5. Centralize `CLI_NAME`, `CONFIG_FILENAME`, and `STATE_DIR` in `vibe.__init__` so `vibe` (public GitHub repository `vibe`, distribution `vibe-harness`) can be renamed cleanly later if needed (e.g., to avoid `PATH` collision with `mistral-vibe`).

## Consequences

- Zero runtime dependency conflicts when installed into arbitrary user environments; fast startup and minimal supply-chain exposure.
- Slightly more explicit CLI parsing with `argparse` than `typer`/`click`, accepted to keep core lean and stdlib-only.
- Public GitHub repository, CLI command, and Python import package are `vibe`, while the package distribution name is `vibe-harness`.
