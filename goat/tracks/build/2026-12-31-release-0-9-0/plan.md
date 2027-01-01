# Build Plan: Pre-0.9.0 Hardening Fixes and Release Prep

- **ADR:** [Multi-Member and Multi-Agent Concurrency Hardening](../../../map/adrs/2026-12-30-multi-member-and-agent-concurrency.md)
- **Specs:** [cli-contract.md](../../../map/specs/features/core/cli-contract.md), [tracks-status.md](../../../map/specs/features/core/tracks-status.md)
- **Standard:** [release.md](../../../craft/release.md)
- **Owns:** src/baa/, packs/checks/, goat/gear/, goat/craft/swarm.md, skills/, action.yml, .claude-plugin/plugin.json, .codex-plugin/plugin.json, .cursor-plugin/plugin.json, gemini-extension.json, README.md, CHANGELOG.md, goat/map/specs/features/core/, tests/

## Goal

Fix the 5 remaining pre-release concurrency and PR-diff gaps (without modifying any protected files) and prepare the `0.9.0` release bump across all versioned surfaces.

## Scope

1. Pre-release fixes:
   - `packs/checks/floor_guard.py`: add `GIT_OPTIONAL_LOCKS=0` and `GOAT_BASE_REF` merge-base PR diffing.
   - `src/baa/cli/check_cmd.py`: honor `GOAT_BASE_REF` when `--base` is omitted.
   - Add `GIT_OPTIONAL_LOCKS=0` to `skills/goat-scout/scripts/scout.py`, `goat/gear/03_cli_docs_and_hooks.py`, `packs/checks/{ipynb_clean,no_emoji,no_emoji_ascii,no_local_paths}.py`, and `action.yml`.
   - Support leading `**/` globs in `_glob_variants` (`src/baa/core/tracks.py`, `packs/checks/work_item_guard.py`, and byte-identical `goat/gear/04_work_item_guard.py`).
   - Document `fetch-depth: 0` for CI onboarding and sync `goat/craft/swarm.md` and `skills/goat-trail/SKILL.md`.
2. Release bump `0.8.1` -> `0.9.0`:
   - `src/baa/core/models.py`, plugin manifests, skills, `commands.md`, `cli-contract.md`, `README.md`, `tests/e2e/test_v2_workflow.py`, and `CHANGELOG.md`.
3. Regression tests covering `floor_guard.py` `GOAT_BASE_REF`, `GIT_OPTIONAL_LOCKS=0` across pack checks, leading `**/` globs in `tracks.py` and `work_item_guard.py`, and `GOAT_BASE_REF` symmetry in `baa check`.

## Verification

- `ruff check .`
- `pyright`
- `tach check`
- `pytest -q`
- `python skills/goat-trail/scripts/baa.py --version` (`baa 0.9.0`)
- `python skills/goat-trail/scripts/baa.py status`
- `python skills/goat-trail/scripts/baa.py check`
