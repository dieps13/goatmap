# Debug Issue: `branch-guard` Fails on Clean `main` Checkouts in CI

- **Date:** 2026-12-28
- **Spec:** [profiles-and-modes.md](../../../map/specs/features/core/profiles-and-modes.md)
- **ADR:** [2026-12-28-control-plane-hardening-and-branch-guard.md](../../../map/adrs/2026-12-28-control-plane-hardening-and-branch-guard.md)

## Symptom

GitHub Actions CI run `52261409881` (and follow-up push `52264256148`) failed 10/11 -> exit `1` on `ubuntu-latest` and `windows-latest` (Python 3.11 and 3.12) at the final `baa check` step:

`[FAIL] branch-guard | protected-branch (Active branch 'main' is protected by [git].protect_branches)`

All other 10 checks passed.

## Root Cause

`src/goatmap/gates/branch_guard.py` checked only `branch in config.git.protect_branches` without checking whether the working tree or index had uncommitted changes (`get_dirty_count(safe_root) > 0`). Any clean checkout on `main` (such as CI runs after push or a fresh clone) failed `branch-guard` even though nothing was being edited or committed on `main`.

## Scope

- Update `run_branch_guard()` to fail only when `branch in config.git.protect_branches` and `get_dirty_count(safe_root) > 0`.
- Update `profiles-and-modes.md` contract description.
- Add clean-`main` pass and dirty-`main` fail coverage in `tests/unit/test_control_hardening.py` and `tests/e2e/test_v2_workflow.py`.
- Leave `.github/workflows/ci.yml` and all `[protected].files` untouched.
