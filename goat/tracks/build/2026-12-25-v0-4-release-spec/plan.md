# Build Plan: v0.4 Release Spec and Real Track Dogfooding

- **Release Specs:** [v0.4 Release Spec](../../../map/specs/releases/v0-4.md), [v0.3 Release Spec](../../../map/specs/releases/v0-3.md)
- **Standards:** [testing.md](../../../craft/testing.md), [commit.md](../../../craft/commit.md)

## Goal

Document the shipped `0.4.0` release under `goat/map/specs/releases/v0-4.md`, scope `v0-3.md` ADR links cleanly back to `v0.3`, and begin dogfooding real `goat/tracks/build/` records with strict LF line endings so `Plan-SHA` matches identically on Windows and Linux.

## Affected Paths

- `goat/map/specs/releases/v0-4.md` (new)
- `goat/map/specs/releases/v0-3.md` (trim v0.4 ADR links)
- `goat/tracks/build/2026-12-25-remove-vitepress-website/` (`plan.md` + `runs/2026-12-25_agent.md`)
- `goat/tracks/build/2026-12-25-v0-4-release-spec/` (`plan.md` + `runs/2026-12-25_agent.md`)

## Verification

- All modified and added Markdown files use strict LF (`\n`), pure ASCII, and no UTF-8 BOM.
- `.venv\Scripts\ruff.exe check .`, `.venv\Scripts\pyright.exe`, `.venv\Scripts\tach.exe check`, `.venv\Scripts\pytest.exe -q`, `.venv\Scripts\gmap.exe status`, `.venv\Scripts\gmap.exe status --all`, and `.venv\Scripts\gmap.exe check` exit `0`.
- `gmap status --all` derives `DONE` for `build/2026-12-25-remove-vitepress-website` and `IN_PROGRESS` for `build/2026-12-25-v0-4-release-spec` before Gate 2 commit.
