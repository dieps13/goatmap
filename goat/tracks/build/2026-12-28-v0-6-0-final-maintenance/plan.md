# Build Plan: Final v0.6.0 Maintenance Batch (#1-#15)

- **Date:** 2026-12-28
- **Spec:** [init-scaffold.md](../../../map/specs/features/core/init-scaffold.md), [markdown-dag.md](../../../map/specs/features/core/markdown-dag.md), [tracks-status.md](../../../map/specs/features/core/tracks-status.md), [goat-scout.md](../../../map/specs/features/core/goat-scout.md), [cli-contract.md](../../../map/specs/features/core/cli-contract.md)
- **Standards:** [testing.md](../../../craft/testing.md)
- **Depends-On:** none

## Scope

1. Branch `fix/v0-6-0-final-maintenance` from `main` (`68f08c7`) and execute Gate 1 approved Option 1 (#1-#15), with approved protected file edits limited to `tach.toml` and `.githooks/pre-commit`.
2. Core fixes (#3, #7, #8, #14): `.venv` and Windows `Scripts/` lookup in `resolve_executable`, strict unknown-key rejection in `goat/config.toml`, hex SHA commit validation and post-`ERROR` `BLOCKED` derivation in `tracks.py`, and `GIT_TERMINAL_PROMPT=0` plus dead filter removal in `map.py`.
3. CLI, gate, and boundary fixes (#1, #2, #11, #12): preserve custom fenced `AGENTS.md` on `baa init` without `--force`, enforce on-disk case matching in `markdown-dag`, export 4 missing symbols in `tach.toml` and reuse `list_matching_tags` in `branch_guard.py`, and deduplicate subprocess tree execution between `external_commands.py` and `gear_checks.py`.
4. Skill, pack, and hook fixes (#4, #5, #6, #9, #13, #15): full member lists, configFiles blueprint tracking, resolved temp dir slug, and hardened preflight in `goat-scout/scout.py`; untracked file scanning and timeout handling in `floor_guard.py`; track-closing parity in `work_item_guard.py` and `04_work_item_guard.py`; simplified `.githooks/pre-commit` and template; binary-safe `no_local_paths.py`.
5. Docs sync (#10) in `README.md` and `CHANGELOG.md` (keep version `0.6.0`).
6. Add pass/fail/error regression tests across `tests/e2e/test_v2_workflow.py` and affected unit test modules.
7. Run full verification suite and stop at Gate 2 without committing, tagging, or pushing.

## Verification

- `.venv\Scripts\ruff.exe check .`
- `.venv\Scripts\pyright.exe`
- `.venv\Scripts\tach.exe check`
- `.venv\Scripts\pytest.exe -q`
- `.venv\Scripts\baa.exe status --all`
- `.venv\Scripts\baa.exe check --allow-protected`
- `.venv\Scripts\python.exe skills\goat-scout\scout.py . --impact tests/unit/test_tracks.py`
