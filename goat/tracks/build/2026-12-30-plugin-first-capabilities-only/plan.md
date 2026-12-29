# Build Plan: Pure Plugin-First and Composable Capabilities Cleanup

- **Branch:** `feat/plugin-first-capabilities-only`
- **ADR:** [Pure Plugin-First Distribution and Composable Capabilities Config](../../../map/adrs/2026-12-30-pure-plugin-and-capabilities-config.md)
- **Specs:** [cli-contract.md](../../../map/specs/features/core/cli-contract.md), [init-scaffold.md](../../../map/specs/features/core/init-scaffold.md), [profiles-and-modes.md](../../../map/specs/features/core/profiles-and-modes.md), [tracks-status.md](../../../map/specs/features/core/tracks-status.md), [markdown-dag.md](../../../map/specs/features/core/markdown-dag.md)
- **Protected files:** `pyproject.toml`, `.githooks/pre-commit`, `goat/config.toml`, `goat/LAWS.md`, `tach.toml`

## Goal

Remove remaining PyPI/CLI packaging residue and dead config labels so Goatmap (`0.7.0`) operates strictly as a zero-dependency Agent Plugin + GitHub Action driven by composable `[capabilities]`.

## Scope

1. Strip `[build-system]`, `[project]`, `[project.scripts]`, and `[tool.hatch.*]` from `pyproject.toml`; unify CI, `.githooks/pre-commit`, `AGENTS.md`, `LAWS.md`, `gear/02_zero_runtime_deps.py`, and `scripts/baa.py` on `skills/goat-trail/scripts/baa.py`.
2. Remove `profile` (`prod`/`lab`/`rnd`), `mode`/`reviewer` root keys in `goat/config.toml`, and `baa init --hooks` (plus `githooks_pre-commit.tmpl` and `lab_config.toml.tmpl`); support `--with <caps|none>` and minimal generated `goat/config.toml`.
3. Update `tach.toml` exports, `gear/03_cli_docs_and_hooks.py`, `packs/checks/work_item_guard.py` + `goat/gear/04_work_item_guard.py` (parity preserved), `skills/goat-scout/scripts/scout.py`, plugin manifests, `skills/goat-trail/`, `packs/README.md`, 5 core specs, and Plugin-First `README.md`.
4. Update unit and E2E tests to cover minimal config, unknown-key rejection of `profile`/`mode`/`reviewer`, `--with none`, removed `--profile`/`--hooks` flags, and `02_zero_runtime_deps.py` / `03_cli_docs_and_hooks.py` checks.

## Verification

- `.venv\Scripts\ruff.exe check .`
- `.venv\Scripts\pyright.exe`
- `.venv\Scripts\tach.exe check`
- `.venv\Scripts\pytest.exe -q`
- `.venv\Scripts\python.exe skills/goat-trail/scripts/baa.py status`
- `.venv\Scripts\python.exe skills/goat-trail/scripts/baa.py check --allow-protected`
