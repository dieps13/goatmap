# Build Plan: Multi-Member and Multi-Agent Concurrency Hardening

- **ADR:** [Multi-Member and Multi-Agent Concurrency Hardening](../../../map/adrs/2026-12-30-multi-member-and-agent-concurrency.md)
- **Specs:** [tracks-status.md](../../../map/specs/features/core/tracks-status.md), [cli-contract.md](../../../map/specs/features/core/cli-contract.md), [camp-guard.md](../../../map/specs/features/core/camp-guard.md)
- **Owns:** src/baa/, goat/gear/04_work_item_guard.py, packs/checks/work_item_guard.py, tests/, tach.toml, .github/workflows/ci.yml, goat/map/, skills/goat-trail/references/commands.md

## Goal

Harden Show Me The Goat for concurrent multi-agent runs and multi-member PR workflows (Gate 1 choices `1B + 2A + 3A` with authorized `tach.toml` interface exports only).

## Scope

1. Core (`src/baa/core/`, `tach.toml`):
   - `fs.py`: LF-normalized `read_text_and_sha256`, `atomic_create_new_text`, linked worktree `.venv` fallback in `resolve_executable`.
   - `git_utils.py`: `GIT_OPTIONAL_LOCKS=0`, merge-base aware `get_diff_name_status`, `is_path_tracked_clean`, `list_worktrees`.
   - `config.py`: opt-in `[git].commit_check = "ancestor" | "tracked"` (default `"ancestor"`).
   - `tracks.py`: optional `Owns:` header, shallow-clone and `commit_check` handling, `find_ownership_overlaps`.
   - `__init__.py` and `tach.toml`: expose `atomic_create_new_text`, `find_ownership_overlaps`, `list_worktrees`.
2. Gates (`src/baa/gates/`):
   - `camp_guard.py`: tolerate concurrent `FileNotFoundError` during TTL pruning while failing closed on permission/OS errors.
   - `protected_files.py`, `external_commands.py`, `gear_checks.py`, `__init__.py`: thread `base` and `GOAT_BASE_REF`.
   - `tracks_health.py`: pass `commit_check` and report `track-ownership-overlap`.
3. CLI and Formatters (`src/baa/cli/`):
   - Add `--base` and `GOAT_ACTOR` default for `--actor` in `baa check`; exclusive receipt creation in `check_cmd.py`.
   - Report linked `worktrees` and `track-ownership-overlap` in `status_cmd.py` and `formatters.py`.
4. Gear/Pack check, CI, and Docs:
   - Update `packs/checks/work_item_guard.py` and copy identically to `goat/gear/04_work_item_guard.py`.
   - Set `fetch-depth: 0` in `.github/workflows/ci.yml`.
   - Update `skills/goat-trail/references/commands.md`.
5. Unit and E2E tests covering pass and failure cases across all changes.

## Verification

- `ruff check .`
- `pyright`
- `tach check`
- `pytest -q`
- `python skills/goat-trail/scripts/baa.py status`
- `python skills/goat-trail/scripts/baa.py check --allow-protected` (and verify `--only protected-files` flags only `tach.toml`)
