# Debug Note: Repro

- **Type:** repro
- **Actor:** agent

Observed GitHub Actions run `52261409881` failing across all 4 matrix jobs (`ubuntu-latest`/`windows-latest` x Python `3.11`/`3.12`) solely on `branch-guard`:

- `markdown-dag`, `camp-guard`, `safety`, `protected-files`, `tracks-health`, `gear-checks`, `ruff`, `tach`, `pyright`, `pytest`: all `[PASS]`.
- `branch-guard`: `[FAIL] branch-guard | protected-branch` on clean `main` checkout (`dirty=0`).

Confirmed root cause in `src/goatmap/gates/branch_guard.py`: `run_branch_guard()` never called `get_dirty_count()`.
