# Build Plan: Rename Skill to goat-trail and Release 0.6.0

- **Date:** 2026-12-27
- **Spec:** [prompt-first-onboarding.md](../../../map/specs/features/core/prompt-first-onboarding.md), [cli-contract.md](../../../map/specs/features/core/cli-contract.md)
- **ADR:** [2026-12-27-rename-skill-to-goat-trail.md](../../../map/adrs/2026-12-27-rename-skill-to-goat-trail.md)
- **Standards:** [release.md](../../../craft/release.md), [testing.md](../../../craft/testing.md)
- **Depends-On:** none

## Scope

1. Rename `skills/goatmap/` (`name: goatmap`) to `skills/goat-trail/` (`name: goat-trail`) while keeping the `goatmap` package, plugin name, and `baa` CLI unchanged.
2. Add ADR `2026-12-27-rename-skill-to-goat-trail.md` and update active specs, `goat/craft/release.md`, `skills/goat-scout/SKILL.md`, `README.md`, and tests.
3. Sync version `0.6.0` across `pyproject.toml` (approved protected diff), `src/goatmap/core/models.py`, plugin manifests, `SKILL.md` files, `commands.md`, `cli-contract.md`, `test_v2_workflow.py`, and `CHANGELOG.md`.

## Verification

- `.venv\Scripts\ruff.exe check .`
- `.venv\Scripts\pyright.exe`
- `.venv\Scripts\tach.exe check`
- `.venv\Scripts\pytest.exe -q`
- `.venv\Scripts\baa.exe --version`
- `.venv\Scripts\baa.exe status`
- `.venv\Scripts\baa.exe check --allow-protected`
