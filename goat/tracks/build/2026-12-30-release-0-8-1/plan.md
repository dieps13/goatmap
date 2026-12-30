# Build Plan: Release `v0.8.1`

- **Branch:** `chore/release-0-8-1`
- **Specs:** [CLI Contract](../../../map/specs/features/core/cli-contract.md), [Init Scaffold](../../../map/specs/features/core/init-scaffold.md)
- **Protected files:** `goat/config.toml`

## Goal

Cut patch release `0.8.1` shipping optional `version` in `goat/config.toml`, the refined `README.md` story and onboarding, the Antigravity CLI install command fix, and the `.gitattributes` Shell Linguist fix, and remove `version = 2` from this repo's `goat/config.toml`.

## Scope

1. Remove `version = 2` from `goat/config.toml`.
2. Bump `0.8.0` -> `0.8.1` across `src/baa/core/models.py`, plugin manifests (`.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`, `.cursor-plugin/plugin.json`, `gemini-extension.json`), `skills/goat-trail/SKILL.md`, `skills/goat-scout/SKILL.md`, `skills/goat-trail/references/commands.md`, `goat/map/specs/features/core/cli-contract.md`, `README.md`, `tests/e2e/test_v2_workflow.py`, and `CHANGELOG.md`.
3. Promote `CHANGELOG.md` entries under `## [0.8.1] - 2026-12-30`.

## Verification

- `.venv\Scripts\python.exe skills/goat-trail/scripts/baa.py --version`
- `.venv\Scripts\ruff.exe check .`
- `.venv\Scripts\pyright.exe`
- `.venv\Scripts\tach.exe check`
- `.venv\Scripts\pytest.exe -q`
- `.venv\Scripts\python.exe skills/goat-trail/scripts/baa.py status`
- `.venv\Scripts\python.exe skills/goat-trail/scripts/baa.py check --allow-protected`
