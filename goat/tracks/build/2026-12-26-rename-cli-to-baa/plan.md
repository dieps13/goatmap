# Build Plan: Rename CLI Entrypoint to baa

- **ADR:** [Rename CLI Entrypoint to baa](../../../map/adrs/2026-12-26-rename-cli-to-baa.md)
- **Release Spec:** [v0.4 Release Spec](../../../map/specs/releases/v0-4.md)
- **Standards:** [testing.md](../../../craft/testing.md), [commit.md](../../../craft/commit.md)

## Goal

Rename the active CLI entrypoint from `gmap` to `baa` (`baa init`, `baa status`, `baa check`) across packaging, code, templates, hooks, CI, skills, manifests, docs, specs, and tests while leaving append-only historical records untouched.

## Affected Paths

- `pyproject.toml`, `.githooks/pre-commit`, `goat/LAWS.md` (protected files requiring Gate 2 approval)
- `src/goatmap/core/models.py`, `src/goatmap/cli/*.py`, `src/goatmap/assets/templates/*`
- `.github/workflows/ci.yml`, `goat/gear/03_cli_docs_and_hooks.py`
- `AGENTS.md`, `README.md`, `catalog/**`, `goat/{TRAIL,LEGEND}.md`, `goat/craft/**`, `goat/map/specs/**`, `goat/map/adrs/2026-12-26-rename-cli-to-baa.md`
- `skills/goat-map/**`, `.claude-plugin/*.json`, `.codex-plugin/plugin.json`, `.cursor-plugin/plugin.json`, `gemini-extension.json`
- `tests/e2e/test_v2_workflow.py`, `tests/unit/test_repo_checks.py`, `tests/unit/test_fs.py`
- `goat/tracks/build/2026-12-26-rename-cli-to-baa/` (`plan.md` and `runs/2026-12-26_agent.md`)

## Verification

- Zero remaining `gmap` references outside append-only historical files and this rename's ADR/track.
- All edited and added files use strict LF (`\n`), pure ASCII, and no UTF-8 BOM.
- `.venv\Scripts\baa.exe --version` prints `baa 0.4.1`, and `ruff`, `pyright`, `tach`, `pytest`, `baa status`, and all non-protected `baa check --only <id>` gates exit `0`.
- `baa check --only protected-files` exits `1` flagging only `pyproject.toml`, `.githooks/pre-commit`, and `goat/LAWS.md` until Gate 2 approval.
