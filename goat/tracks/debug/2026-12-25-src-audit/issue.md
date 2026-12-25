# Debug Issue: Source Audit Findings 1-7

- **Release Spec:** [v0.4 Release Spec](../../../map/specs/releases/v0-4.md)
- **Standards:** [testing.md](../../../craft/testing.md), [commit.md](../../../craft/commit.md)

## Symptom

A full code audit of `src/goatmap/` identified 7 concrete correctness, robustness, and usability issues (4 must-fix, 3 should-fix) plus 2 deferred lean/cleanup items (findings 8-9).

## Findings in Scope

1. `goat_gitignore.tmpl` and `goat/.gitignore` do not un-ignore `tracks/build/` when a repo's root `.gitignore` has unanchored `build/`.
2. `src/goatmap/gates/gear_checks.py` discards stdout/stderr on non-0/1 exit codes, leaves `stdin` open, skips process-tree termination on timeout, and skips output sanitization.
3. `src/goatmap/gates/safety_scan.py` reads entire non-binary text files into memory instead of streaming chunks line by line.
4. `src/goatmap/gates/markdown_dag.py` treats root-relative links like `/LICENSE` as filesystem-absolute paths outside the repo root.
5. `src/goatmap/core/map.py` still excludes stale `.goat` instead of top-level `goat/`, and lets private `_` helpers crowd out public symbols.
6. `src/goatmap/core/git_utils.py` does not close `stdin` or set `GIT_TERMINAL_PROMPT=0` inside `run_git`.
7. `src/goatmap/cli/status_cmd.py` hides `track-stale` findings whenever any `track-error` item is also present.

## Acceptance Criteria

- All 7 fixes implemented with zero edits to protected files (`tach.toml`, `pyproject.toml`, `goat/config.toml`, `goat/LAWS.md`, `.githooks/*`).
- Regression tests added for findings 1-7 and verified passing.
- `.venv\Scripts\ruff.exe check .`, `.venv\Scripts\pyright.exe`, `.venv\Scripts\tach.exe check`, `.venv\Scripts\pytest.exe -q`, `.venv\Scripts\gmap.exe status`, `.venv\Scripts\gmap.exe status --all --map`, and `.venv\Scripts\gmap.exe check` exit `0`.
