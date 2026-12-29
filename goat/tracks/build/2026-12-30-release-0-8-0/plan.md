# Build Plan: Release `v0.8.0` and Clean Leftovers

- **Branch:** `chore/release-0-8-0`
- **Specs:** [CLI Contract](../../../map/specs/features/core/cli-contract.md)
- **Protected files:** none

## Goal

Cut release `0.8.0` to align the GitHub tag and `action.yml` reference with `main` (Skills-First pivot, composable `[capabilities]`, `show-me-the-goat` rebrand, and `src/baa/` engine rename), fix the stale `src/goatmap/` path in `.gitattributes`, and remove stale `goatmap` editable-install leftovers from local `.venv`.

## Scope

1. Update `.gitattributes` from `src/goatmap/assets/templates/*.tmpl` to `src/baa/assets/templates/*.tmpl`.
2. Bump version from `0.7.0` to `0.8.0` across `src/baa/core/models.py`, plugin manifests (`.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`, `.cursor-plugin/plugin.json`, `gemini-extension.json`), `skills/goat-trail/SKILL.md`, `skills/goat-scout/SKILL.md`, `skills/goat-trail/references/commands.md`, `goat/map/specs/features/core/cli-contract.md`, `README.md`, `tests/e2e/test_v2_workflow.py`, and `CHANGELOG.md`.
3. Promote `CHANGELOG.md` unreleased entries to `## [0.8.0] - 2026-12-30` and fix stale `src/goatmap/` notes in that section.
4. Remove stale `goatmap` editable artifacts and `baa.exe` from local gitignored `.venv`.

## Verification

- `.venv\Scripts\python.exe skills/goat-trail/scripts/baa.py --version`
- `.venv\Scripts\ruff.exe check .`
- `.venv\Scripts\pyright.exe`
- `.venv\Scripts\tach.exe check`
- `.venv\Scripts\pytest.exe -q`
- `.venv\Scripts\python.exe skills/goat-trail/scripts/baa.py status`
- `.venv\Scripts\python.exe skills/goat-trail/scripts/baa.py check`
