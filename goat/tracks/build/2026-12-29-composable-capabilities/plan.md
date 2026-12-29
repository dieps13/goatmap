# Build Plan: Composable Capabilities (`[capabilities]`, `rnd`, `--with`) and Dogfood Fixes

- **Date:** 2026-12-29
- **Spec:** [profiles-and-modes.md](../../../map/specs/features/core/profiles-and-modes.md), [tracks-status.md](../../../map/specs/features/core/tracks-status.md), [cli-contract.md](../../../map/specs/features/core/cli-contract.md)
- **ADR:** [2026-12-29-composable-capabilities-and-rnd-preset.md](../../../map/adrs/2026-12-29-composable-capabilities-and-rnd-preset.md)
- **Depends-On:** none

## Scope

1. Add `[capabilities]` (`specs`, `briefs`, `literature`) and preset `rnd` in `src/goatmap/core/config.py` without changing `tach.toml`.
2. Support `plan_tracks` -> `log_tracks` `Depends-On:` resolution in `src/goatmap/core/tracks.py`.
3. Replace split DAG tables with one unified capability-gated table in `src/goatmap/gates/markdown_dag.py`.
4. Compose templates and scaffold dirs dynamically from capabilities in `src/goatmap/assets/`, removing default `literature/surveys/_template.md` and adding `goat/tracks/debug`.
5. Add `--profile rnd`, `--with <caps>`, `agents-budget-exceeded` warning, non-git hint, and `capabilities` status output in `src/goatmap/cli/`.
6. Upgrade `packs/checks/{archive_naming,one_way_src_boundary}.py`, add `packs/checks/no_emoji.py`, sync `packs/craft/`, `packs/README.md`, `skills/goat-trail/references/`, specs, and `README.md`.
7. Update and expand unit/E2E tests, sync `D:\projects\recon` config/gear (keeping `.git` absent), and run full verification suite without touching protected files or committing.

## Verification

- `.venv\Scripts\ruff.exe check .`
- `.venv\Scripts\pyright.exe`
- `.venv\Scripts\tach.exe check`
- `.venv\Scripts\pytest.exe -q`
- `.venv\Scripts\baa.exe status --all`
- `.venv\Scripts\baa.exe check`
