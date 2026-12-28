# Build Plan: Headless Goat Scout (Direction 2)

- **Date:** 2026-12-28
- **Spec:** [goat-scout.md](../../../map/specs/features/core/goat-scout.md)
- **ADR:** [2026-12-28-headless-goat-scout.md](../../../map/adrs/2026-12-28-headless-goat-scout.md)
- **Standards:** [testing.md](../../../craft/testing.md)
- **Depends-On:** none

## Scope

1. Record the rejected browser UI decision in `goat/map/rfcs/rejected/2026-12-28-goat-scout-interactive-html-ui.md`, add superseding ADR `goat/map/adrs/2026-12-28-headless-goat-scout.md`, and update `goat/map/specs/features/core/goat-scout.md`.
2. Delete `skills/goat-scout/viewer.html` and strip `--render`, `--tour`, `--open`, `webbrowser`, `build_default_tour()`, `validate_tour()`, and `render_html()` from `skills/goat-scout/scout.py`.
3. Add `render_brief_markdown()` (`brief.md`, `<= 120` lines, `--stdout`), `resolve_impact_node()`, `format_impact_report()` (`--impact <target>`), and `format_diff_report()` (`--diff`) to `skills/goat-scout/scout.py` while keeping `survey.json` `schemaVersion: 1` and OS temp dir defaults intact.
4. Update `skills/goat-scout/SKILL.md`, `README.md`, `skills/goat-trail/references/setup-interview.md`, and `tests/unit/test_goat_scout.py` (verifying `viewer.html` removal, `brief.md`, `--stdout`, `--impact` pass/fail, `--diff`, empty/32-node repos, and exit `2`).
5. Dogfood `scout.py` (`--stdout`, `--impact`, `--diff`) on `D:\projects\vibe` and verify all repository checks exit `0`.

## Verification

- `.venv\Scripts\ruff.exe check .`
- `.venv\Scripts\pyright.exe`
- `.venv\Scripts\tach.exe check`
- `.venv\Scripts\pytest.exe -q`
- `.venv\Scripts\python.exe skills/goat-scout/scout.py . --stdout`
- `.venv\Scripts\python.exe skills/goat-scout/scout.py . --impact src/goatmap/core`
- `.venv\Scripts\python.exe skills/goat-scout/scout.py . --diff`
- `.venv\Scripts\baa.exe status --all`
- `.venv\Scripts\baa.exe check`
