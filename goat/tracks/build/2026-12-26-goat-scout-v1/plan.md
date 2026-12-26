# Build Plan: Goat Scout Brownfield Onboarding Prototype (v1)

- **Date:** 2026-12-26
- **Spec:** [goat-scout.md](../../../map/specs/features/core/goat-scout.md)
- **ADR:** [2026-12-26-goat-scout-prototype.md](../../../map/adrs/2026-12-26-goat-scout-prototype.md)
- **Standards:** [testing.md](../../../craft/testing.md)
- **Depends-On:** none

## Scope

1. Promote `goat/map/rfcs/open/2026-12-26-goat-scout-brownfield-tour.md` to `goat/map/rfcs/promoted/`, add ADR and feature spec.
2. Implement the three-file zero-dependency prototype under `skills/goat-scout/` (`SKILL.md`, `scout.py`, `viewer.html`).
3. Add strict unit and integration tests in `tests/unit/test_goat_scout.py` covering pass (`0`), fail (`1`), and error (`2`) outcomes.
4. Dogfood `scout.py` and `--render` against this repository into an OS temporary directory and verify all repository checks pass with zero untracked artifacts inside the repo.

## Verification

- `.venv\Scripts\ruff.exe check .`
- `.venv\Scripts\pyright.exe`
- `.venv\Scripts\tach.exe check`
- `.venv\Scripts\pytest.exe -q`
- `.venv\Scripts\baa.exe status`
- `.venv\Scripts\baa.exe check`
