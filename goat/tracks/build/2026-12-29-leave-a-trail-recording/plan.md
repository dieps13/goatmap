# Plan: Leave a Trail Recording, Check Receipts, and Spec Sync

- **ADR:** [Leave a Trail Philosophy, Recorded Checks, and Ancestry Guard](../../../map/adrs/2026-12-29-leave-a-trail-and-recorded-checks.md)
- **Specs:** [CLI Contract](../../../map/specs/features/core/cli-contract.md), [Tracks and Status](../../../map/specs/features/core/tracks-status.md)

## Scope

1. Fold in the 5 synced core docs already modified on branch (`LEGEND.md`, `init-scaffold.md`, `markdown-dag.md`, `profiles-and-modes.md`, `tracks-status.md`).
2. Add `is_shallow_repo` and `commit_is_ancestor` in `src/goatmap/core/git_utils.py`, and enforce ancestry in `src/goatmap/core/tracks.py` on non-shallow repos.
3. Add `baa check --record <track>/<id>` and `--actor <name>` in `src/goatmap/cli/__init__.py` and `src/goatmap/cli/check_cmd.py` (full check only; `Commit: <HEAD>` only when pass and `dirty == 0`).
4. Expand `goat/gear/03_cli_docs_and_hooks.py` to scan all core feature specs plus `skills/goat-trail/SKILL.md` and `skills/goat-trail/references/commands.md`.
5. Update `README.md`, `goat/TRAIL.md`, `goat/LEGEND.md`, `goat/map/adrs/_template.md`, templates (`TRAIL`, `LEGEND`, `adrs_template`, `assets/__init__.py`), `skills/goat-trail/`, specs, and `CHANGELOG.md` (`## [Unreleased]`, keeping version `0.6.0`).
6. Add E2E and unit tests in `tests/e2e/test_v2_workflow.py`, `tests/unit/test_tracks.py`, and `tests/unit/test_repo_checks.py`.
7. Leave `D:\projects\recon` and all protected files untouched.

## Verification

- `.venv\Scripts\ruff.exe check .`
- `.venv\Scripts\pyright.exe`
- `.venv\Scripts\tach.exe check`
- `.venv\Scripts\pytest.exe -q`
- `.venv\Scripts\baa.exe status`
- `.venv\Scripts\baa.exe check`
