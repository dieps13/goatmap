# Build Plan: Prompt-First Agent Onboarding and Packs-as-Mods

- **Date:** 2026-12-27
- **Spec:** [prompt-first-onboarding.md](../../../map/specs/features/core/prompt-first-onboarding.md)
- **ADR:** [2026-12-27-prompt-first-onboarding-and-packs-mods.md](../../../map/adrs/2026-12-27-prompt-first-onboarding-and-packs-mods.md)
- **Standards:** [testing.md](../../../craft/testing.md)
- **Depends-On:** none

## Scope

1. Promote `goat/map/rfcs/open/2026-12-26-prompt-first-onboarding-and-packs-mods.md` to `promoted/`, add ADR and feature spec.
2. Add on-demand `skills/goatmap/references/setup-interview.md` and link it from `skills/goatmap/SKILL.md`.
3. Add copy-paste onboarding prompts to `README.md` and `packs/README.md` with Gate 1 and non-destructive safeguards.
4. Update `tests/unit/test_plugin_skill.py` to cover `setup-interview.md` and prompt-first docs.

## Verification

- `.venv\Scripts\ruff.exe check .`
- `.venv\Scripts\pyright.exe`
- `.venv\Scripts\tach.exe check`
- `.venv\Scripts\pytest.exe -q`
- `.venv\Scripts\baa.exe status`
- `.venv\Scripts\baa.exe check`
