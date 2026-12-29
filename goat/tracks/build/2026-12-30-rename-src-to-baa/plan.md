# Build Plan: Rename Internal Engine Package to `src/baa/`

- **Branch:** `refactor/rename-src-to-baa`
- **ADR:** [Rename Internal Engine Package to `src/baa/`](../../../map/adrs/2026-12-30-rename-engine-package-to-baa.md)
- **Protected files:** `tach.toml`, `goat/LAWS.md`

## Goal

Move `src/goatmap/` to `src/baa/` (`baa.{core,assets,gates,cli}`, `BaaConfig`, `BaaError`), clean up remaining `Goatmap` labels in active templates/specs/release docs, keep version `0.7.0`, and verify all checks green.

## Scope

1. Move `src/goatmap/` -> `src/baa/` and rename imports, symbols (`BaaConfig`, `BaaError`), and `baa.py` bootstrap lookup.
2. Update `tach.toml`, `goat/LAWS.md`, `goat/gear/02_zero_runtime_deps.py`, and `goat/gear/03_cli_docs_and_hooks.py`.
3. Clean up `LEGEND.md.tmpl`, `init_cmd.py`, `AGENTS.md`, `README.md`, `goat/craft/release.md`, core feature specs, and `CHANGELOG.md`.
4. Update all 17 test files under `tests/` and run the full verification suite.

## Verification

- `.venv\Scripts\ruff.exe check .`
- `.venv\Scripts\pyright.exe`
- `.venv\Scripts\tach.exe check`
- `.venv\Scripts\pytest.exe -q`
- `.venv\Scripts\python.exe skills/goat-trail/scripts/baa.py status`
- `.venv\Scripts\python.exe skills/goat-trail/scripts/baa.py check --allow-protected`
