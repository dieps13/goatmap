# Build Plan: Source Lean Cleanup (Findings 8-9)

- **Release Spec:** [v0.4 Release Spec](../../../map/specs/releases/v0-4.md)
- **Standards:** [testing.md](../../../craft/testing.md), [commit.md](../../../craft/commit.md)

## Goal

Remove dead parameter and unused `src/goatmap/core/` helpers (`preserve_newlines`, `list_untracked_files`, `sha256_file`, `format_codebase_map_json`), update `tach.toml` public exports accordingly, and consolidate the 8 duplicate `_elapsed_ms` helpers into a single `goatmap.core.elapsed_ms` function using `time.perf_counter()`.

## Affected Paths

- `src/goatmap/core/{__init__,models,git_utils,fs,map}.py`
- `tach.toml` (protected file: export list diff requires Gate 2 approval)
- `src/goatmap/cli/{init_cmd,status_cmd}.py`
- `src/goatmap/gates/{camp_guard,external_commands,gear_checks,markdown_dag,protected_files,safety_scan}.py`
- `tests/unit/{test_fs,test_git_utils,test_map}.py`
- `goat/tracks/build/2026-12-25-src-lean-cleanup/` (`plan.md` and `runs/2026-12-25_agent.md`)

## Verification

- All modified and added files use strict LF (`\n`), pure ASCII, and no UTF-8 BOM.
- `.venv\Scripts\ruff.exe check .`, `.venv\Scripts\pyright.exe`, `.venv\Scripts\tach.exe check`, `.venv\Scripts\pytest.exe -q`, `.venv\Scripts\gmap.exe status`, and all non-protected `gmap check --only <id>` gates exit `0`.
- `gmap check --only protected-files` exits `1` flagging only `tach.toml` until Gate 2 authorizes `GOAT_ALLOW_PROTECTED=1`.
