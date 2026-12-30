# Build Plan: Make `version` Optional in `goat/config.toml`

- **Branch:** `refactor/optional-config-version`
- **Specs:** [Init Scaffold](../../../map/specs/features/core/init-scaffold.md), [Capabilities and Init-Time Control Modes](../../../map/specs/features/core/profiles-and-modes.md)
- **Protected files:** none (`goat/config.toml` in this repo is left untouched to prove backwards compatibility)

## Goal

Remove `version = 2` from newly generated `goat/config.toml` files, core specs, and `README.md`, while making `version` optional in `load_config()` (defaulting to `2` so existing configs keep passing and invalid values still fail).

## Scope

1. Update `src/baa/core/config.py` so missing `version` defaults to `2`, explicit `version = 2` stays valid, and any other value raises `ConfigError`.
2. Remove `version = 2` from `src/baa/assets/templates/goat_config.toml.tmpl`, `README.md`, `goat/map/specs/features/core/init-scaffold.md`, and `goat/map/specs/features/core/profiles-and-modes.md`.
3. Record the change under `## [Unreleased]` in `CHANGELOG.md`.
4. Update `tests/unit/test_assets.py` and `tests/unit/test_config.py`.

## Verification

- `.venv\Scripts\ruff.exe check .`
- `.venv\Scripts\pyright.exe`
- `.venv\Scripts\tach.exe check`
- `.venv\Scripts\pytest.exe -q`
- `.venv\Scripts\python.exe skills/goat-trail/scripts/baa.py status`
- `.venv\Scripts\python.exe skills/goat-trail/scripts/baa.py check`
