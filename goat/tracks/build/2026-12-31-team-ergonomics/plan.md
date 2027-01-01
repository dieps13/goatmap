# Build Plan: Team Ergonomics (`require_owns`, Auto Actor, Boot Guidance)

- **ADR:** [Multi-Member and Multi-Agent Concurrency Hardening](../../../map/adrs/2026-12-30-multi-member-and-agent-concurrency.md)
- **Specs:** [tracks-status.md](../../../map/specs/features/core/tracks-status.md), [cli-contract.md](../../../map/specs/features/core/cli-contract.md)
- **Owns:** src/baa/core/config.py, src/baa/core/fs.py, src/baa/core/git_utils.py, src/baa/gates/tracks_health.py, src/baa/gates/external_commands.py, src/baa/gates/__init__.py, src/baa/cli/status_cmd.py, src/baa/cli/check_cmd.py, src/baa/cli/__init__.py, src/baa/cli/formatters.py, src/baa/assets/templates/TRAIL.md.tmpl, src/baa/assets/templates/lab_TRAIL.md.tmpl, src/baa/assets/templates/goat_config.toml.tmpl, packs/checks/work_item_guard.py, goat/gear/04_work_item_guard.py, packs/craft/swarm.md, goat/craft/swarm.md, goat/TRAIL.md, skills/goat-trail/, goat/map/specs/features/core/, action.yml, .github/workflows/ci.yml, goat/config.toml, .githooks/pre-commit, CHANGELOG.md, tests/unit/, tests/e2e/test_v2_workflow.py

## Goal

Add opt-in `[tracks].require_owns` (including diff-vs-`Owns:` enforcement), automatic `git config user.name` actor fallback, linked-worktree venv/status hardening, `work_item_guard.py` scoping fixes, fail-closed `action.yml` base detection (`pull_request` and `merge_group`), and coordinator/worktree doc rules for PR #19 (`v0.9.0`).

## Scope

1. `src/baa/core/config.py`, `src/baa/gates/tracks_health.py`, `src/baa/gates/__init__.py`, `src/baa/cli/status_cmd.py`, `.github/workflows/ci.yml`: opt-in `[tracks].require_owns` enforcing `track-missing-owns` and `track-owns-violation` (with `--base`).
2. `src/baa/core/fs.py`, `src/baa/gates/external_commands.py`, `src/baa/core/git_utils.py`, `src/baa/cli/formatters.py`: linked-worktree relative `.venv/` fallback, `VIRTUAL_ENV`/`PATH` propagation for venv tools, and `current`/`locked`/`prunable` flags in `list_worktrees()`.
3. `packs/checks/work_item_guard.py`, `goat/gear/04_work_item_guard.py`: scope checks to `touched_tracks` when present and enforce `Owns:` on 1-2 file edits when governed.
4. `action.yml`: fail closed (exit `2`) when `pull_request` or `merge_group` base ref cannot be resolved (e.g. missing `fetch-depth: 0`).
5. `src/baa/cli/check_cmd.py`, `src/baa/cli/__init__.py`: slugified `git config user.name` actor fallback (`--actor` -> `GOAT_ACTOR` -> `git config user.name` -> `"agent"`).
6. Templates, playbooks, `goat/TRAIL.md`, `skills/goat-trail/`, core specs, and `CHANGELOG.md`: team onboarding, shared `git stash` ban, worker boundaries, coordinator conflict/rebase rules, and config hints.
7. Regression tests in `tests/unit/` and `tests/e2e/test_v2_workflow.py`.

## Verification

- `ruff check .`
- `pyright`
- `tach check`
- `python skills/goat-trail/scripts/baa.py --version` (`baa 0.9.0`)
- `python skills/goat-trail/scripts/baa.py status`
- `python skills/goat-trail/scripts/baa.py check`
