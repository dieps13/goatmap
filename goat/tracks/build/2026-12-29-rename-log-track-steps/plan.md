# Build Plan: Rename Log-Track Folder from `notes/` to `steps/`

- **Date:** 2026-12-29
- **Spec:** [tracks-status.md](../../../map/specs/features/core/tracks-status.md)
- **ADR:** [2026-12-29-rename-log-track-steps.md](../../../map/adrs/2026-12-29-rename-log-track-steps.md)
- **Depends-On:** none

## Scope

1. Branch `feat/rename-log-track-steps` from `main` without modifying any protected files.
2. Rename the log-track entry directory (`debug`, `survey`, and any `[tracks].log_tracks`) from `notes/` to `steps/` in `src/goatmap/core/tracks.py` with clean cutover (no legacy `notes/` fallback).
3. Update log-track references in templates under `src/goatmap/assets/templates/` (`TRAIL.md.tmpl`, `LEGEND.md.tmpl`, `lab_TRAIL.md.tmpl`, `lab_LEGEND.md.tmpl`), keeping unrelated "notes" prose intact.
4. Update `packs/checks/work_item_guard.py` and `goat/gear/04_work_item_guard.py` identically.
5. Add append-only ADR `goat/map/adrs/2026-12-29-rename-log-track-steps.md`, update `goat/map/specs/features/core/tracks-status.md`, `goat/TRAIL.md`, and `goat/LEGEND.md`, and migrate the two historical debug folders via `git mv`.
6. Update `tests/unit/test_tracks.py`, `tests/e2e/test_v2_workflow.py`, and `tests/unit/test_control_hardening.py` with regression coverage for `steps/` and non-fallback legacy `notes/`.

## Verification

- `.venv\Scripts\ruff.exe check .`
- `.venv\Scripts\pyright.exe`
- `.venv\Scripts\tach.exe check`
- `.venv\Scripts\pytest.exe -q`
- `.venv\Scripts\baa.exe status --all`
- `.venv\Scripts\baa.exe check`
