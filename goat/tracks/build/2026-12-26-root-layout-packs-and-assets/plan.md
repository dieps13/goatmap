# Build Plan: Move Assets to .github/assets and Rename Catalog to Packs

- **Release Spec:** [v0.4 Release Spec](../../../map/specs/releases/v0-4.md)
- **Standards:** [testing.md](../../../craft/testing.md), [commit.md](../../../craft/commit.md)

## Goal

Tidy the repository root by moving mascot and logo files from `assets/` to `.github/assets/` and renaming the opt-in playbook and check repository from `catalog/` to `packs/` (`packs/craft/` and `packs/checks/`) with matching updates across plugin manifests, skill references, active specs, docs, and tests.

## Affected Paths

- `.github/assets/{mascot.jpg,logo.svg}` (moved from `assets/`)
- `packs/` (moved from `catalog/`), including `packs/README.md` and `packs/checks/*.py` docstrings
- `skills/goatmap/SKILL.md` and `skills/goatmap/references/packs-menu.md` (renamed from `catalog-menu.md`)
- `.codex-plugin/plugin.json`, `README.md`
- `goat/map/specs/features/core/init-scaffold.md`, `goat/map/specs/features/core/profiles-and-modes.md`, `goat/map/specs/releases/v0-3.md`, `goat/map/specs/releases/v0-4.md`
- `tests/unit/test_pack_checks.py` (renamed from `test_catalog_checks.py`), `tests/unit/test_plugin_skill.py`
- `goat/tracks/build/2026-12-26-root-layout-packs-and-assets/` (`plan.md` and `runs/2026-12-26_agent.md`)

## Verification

- Zero remaining `catalog` references outside append-only historical files and the 3 historical ADR citations to `2026-12-24-v0-3-minimal-init-stds-and-catalog.md`.
- Zero remaining root `assets/` references outside historical files.
- Strict LF, pure ASCII, and no UTF-8 BOM across all modified and added text files.
- `.venv\Scripts\ruff.exe check .`, `.venv\Scripts\pyright.exe`, `.venv\Scripts\tach.exe check`, `.venv\Scripts\pytest.exe -q`, `.venv\Scripts\baa.exe status`, and `.venv\Scripts\baa.exe check` exit `0`.
