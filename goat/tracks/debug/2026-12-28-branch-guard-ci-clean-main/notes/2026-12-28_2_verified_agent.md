# Debug Note: Verified

- **Type:** verified
- **Actor:** agent
- **Commit:** f39eae3

Updated `src/goatmap/gates/branch_guard.py` to call `get_dirty_count(safe_root)` only when `branch in config.git.protect_branches`, passing on clean checkouts (`dirty_count == 0`) while blocking uncommitted changes (`dirty_count > 0`) on protected branches.

## Verification

- `ruff check .` -> exit `0`
- `pyright` -> exit `0` (`0 errors`)
- `tach check` -> exit `0`
- `pytest -q` -> exit `0` (`145 passed`)
- `baa status --all` -> exit `0` (`5 passed`)
- `baa check` -> exit `0` (`11 passed`)
