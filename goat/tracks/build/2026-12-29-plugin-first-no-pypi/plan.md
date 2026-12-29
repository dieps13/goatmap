# Plan: Plugin-First Distribution, GitHub Action, and Opt-In Hooks

- **ADR:** [Plugin-First Distribution and Opt-In Hooks](../../../map/adrs/2026-12-29-plugin-first-distribution-and-opt-in-hooks.md)
- **Specs:** [CLI Contract](../../../map/specs/features/core/cli-contract.md), [Headless Goat Scout](../../../map/specs/features/core/goat-scout.md)

## Scope

1. Add zero-dependency plugin launcher `skills/goat-trail/scripts/baa.py`, move `skills/goat-scout/scout.py` to `skills/goat-scout/scripts/scout.py`, add root composite `action.yml`, and remove `.github/workflows/publish.yml`.
2. Make `.githooks/pre-commit` opt-in via `baa init --hooks` (`assets/__init__.py`, `mode_strict.tmpl`, `mode_rule_strict.tmpl`, `cli/__init__.py`, `cli/init_cmd.py`, `cli/status_cmd.py`).
3. Update `skills/goat-trail/`, `skills/goat-scout/SKILL.md`, `README.md`, `cli-contract.md`, `goat-scout.md`, `goat/craft/release.md`, and `CHANGELOG.md` (`## [Unreleased]`, keeping version `0.6.0`).
4. Update existing unit/E2E tests and add isolated `--without-pip` venv runner and `action.yml` tests in `tests/unit/test_plugin_skill.py`.
5. Leave `D:\projects\recon` untouched and do not modify protected files in `D:\projects\vibe`.

## Verification

- `.venv\Scripts\ruff.exe check .`
- `.venv\Scripts\pyright.exe`
- `.venv\Scripts\tach.exe check`
- `.venv\Scripts\pytest.exe -q`
- `.venv\Scripts\baa.exe status`
- `.venv\Scripts\baa.exe check`
