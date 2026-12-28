# Build Plan: Control-Plane Hardening and Opt-In Branch/Tag Guard

- **Date:** 2026-12-28
- **Spec:** [cli-contract.md](../../../map/specs/features/core/cli-contract.md), [profiles-and-modes.md](../../../map/specs/features/core/profiles-and-modes.md), [tracks-status.md](../../../map/specs/features/core/tracks-status.md)
- **ADR:** [2026-12-28-control-plane-hardening-and-branch-guard.md](../../../map/adrs/2026-12-28-control-plane-hardening-and-branch-guard.md)
- **Standards:** [testing.md](../../../craft/testing.md)
- **Depends-On:** none

## Scope

1. Branch `feat/harden-goat-control` from `main` (`5da56e4`), add ADR, update `cli-contract.md`, `profiles-and-modes.md`, and `tracks-status.md`, and open this track plan.
2. Core config, git helper, and 2 new core checks (`tracks-health`, `branch-guard`):
   - `src/goatmap/core/config.py`: add `GitConfig`, `protect_branches`/`protect_after_tag` parsing, and 7 `CORE_CHECK_IDS`.
   - `src/goatmap/core/git_utils.py`: add `list_matching_tags(repo_root, pattern)`.
   - `src/goatmap/core/__init__.py`: export `GitConfig` and `list_matching_tags`.
   - `src/goatmap/gates/tracks_health.py`, `src/goatmap/gates/branch_guard.py`, and `src/goatmap/gates/__init__.py`: wire both checks in `--fast` and full modes with `allow_main`.
3. CLI flags and templates:
   - `src/goatmap/cli/check_cmd.py`, `src/goatmap/cli/__init__.py`, `src/goatmap/cli/init_cmd.py`, and `src/goatmap/assets/__init__.py`.
   - `src/goatmap/assets/templates/`: config templates (`{{GIT_SECTION_TOML}}`) plus `AGENTS`, `LAWS`, `TRAIL`, and `LEGEND` templates.
4. Work-item guard pack/gear, approved protected files (`goat/config.toml`, `goat/LAWS.md`), and governance docs (`AGENTS.md`, `goat/TRAIL.md`, `goat/LEGEND.md`, `goat/craft/commit.md`, `packs/craft/commit.md`, `packs/README.md`, `skills/goat-trail/`).
5. Unit tests (`tests/unit/test_control_hardening.py`) and E2E test (`tests/e2e/test_v2_workflow.py`) proving failures and opt-in tag/branch behavior.
6. Verify all checks green, record run file, and stop at Gate 2 without committing, pushing, or merging.

## Verification

- `.venv\Scripts\ruff.exe check .`
- `.venv\Scripts\pyright.exe`
- `.venv\Scripts\tach.exe check`
- `.venv\Scripts\pytest.exe -q`
- `.venv\Scripts\baa.exe status --all`
- `.venv\Scripts\baa.exe check --allow-protected`
