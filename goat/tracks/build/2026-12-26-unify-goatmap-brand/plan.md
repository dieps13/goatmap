# Build Plan: Unify Branding to goatmap / Goatmap

- **Release Spec:** [v0.4 Release Spec](../../../map/specs/releases/v0-4.md)
- **Standards:** [testing.md](../../../craft/testing.md), [commit.md](../../../craft/commit.md)

## Goal

Unify the active repository, package, skill, plugin manifest, and prose branding from `goat-map` / `GoatMap` to `goatmap` / `Goatmap` while leaving append-only historical records and internal Python class/constant identifiers untouched.

## Affected Paths

- `pyproject.toml`, `.githooks/pre-commit` (protected files requiring Gate 2 approval)
- `skills/goatmap/` (moved from `skills/goat-map/`)
- `.claude-plugin/marketplace.json`, `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`, `.cursor-plugin/plugin.json`, `gemini-extension.json`
- `AGENTS.md`, `README.md`, `goat/LEGEND.md`, `goat/TRAIL.md`, `goat/map/specs/features/core/*.md`, `goat/map/specs/releases/*.md`
- `src/goatmap/` docstrings and `src/goatmap/assets/templates/` (`githooks_pre-commit.tmpl`, `LEGEND.md.tmpl`, `README.md.tmpl`, `lab_README.md.tmpl`)
- `tests/unit/test_plugin_skill.py`, `tests/e2e/test_v2_workflow.py`
- `goat/tracks/build/2026-12-26-unify-goatmap-brand/` (`plan.md` and `runs/2026-12-26_agent.md`)

## Verification

- Zero remaining `goat-map` or standalone `GoatMap` references outside append-only historical files and the historical ADR link citation in `v0-4.md`.
- Local identifiers (`GoatMapConfig`, `GoatMapError`, `_GoatMapArgumentParser`, `GOAT_MAP`) remain untouched.
- All edited and added files use strict LF, pure ASCII, and no UTF-8 BOM.
- Editable package reinstalled as `goatmap` (`0.4.1`), `.venv\Scripts\baa.exe --version` prints `baa 0.4.1`, and `ruff`, `pyright`, `tach`, `pytest`, `baa status`, and non-protected `baa check --only <id>` gates exit `0`.
- `baa check --only protected-files` exits `1` flagging only `pyproject.toml` and `.githooks/pre-commit` until Gate 2 approval.
