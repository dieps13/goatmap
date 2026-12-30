# Build Plan: Multi-Member and Multi-Agent Concurrency Wave 2

- **ADR:** [Multi-Member and Multi-Agent Concurrency Hardening](../../../map/adrs/2026-12-30-multi-member-and-agent-concurrency.md)
- **Specs:** [tracks-status.md](../../../map/specs/features/core/tracks-status.md), [cli-contract.md](../../../map/specs/features/core/cli-contract.md)
- **Owns:** src/baa/, packs/checks/work_item_guard.py, goat/gear/04_work_item_guard.py, action.yml, .github/workflows/ci.yml, packs/craft/swarm.md, README.md, tests/, goat/map/specs/features/core/

## Goal

Close remaining concurrency races, receipt ordering edge cases, `work_item_guard.py` `Owns:` bypass on track-creating PRs, `/**/` glob matching, case-colliding track IDs, and automatic PR `--base` wiring without editing protected files (`.githooks/pre-commit` deferred).

## Scope

1. Concurrency races and ordering:
   - `src/baa/core/map.py`: add `GIT_OPTIONAL_LOCKS=0` and ignore `FileNotFoundError` on vanished files during `read_bytes()`.
   - `src/baa/gates/safety_scan.py`: skip atomic `.*.tmp` files and ignore `FileNotFoundError` on vanished files.
   - `src/baa/gates/markdown_dag.py`: ignore vanished files (`SafetyError` caused by `FileNotFoundError` when `not os.path.lexists`).
   - `src/baa/cli/check_cmd.py`: use microsecond timestamp (`%Y-%m-%d_%H%M%S_%f`) and zero-padded `_0001` collision suffix.
2. Track ownership and cross-OS safety:
   - `src/baa/core/tracks.py`: match `/**/` glob variants in `_owns_patterns_overlap` and flag case-colliding item IDs inside the same track as `ERROR`.
   - `packs/checks/work_item_guard.py` and `goat/gear/04_work_item_guard.py`: enforce `Owns:` on PRs touching `goat/tracks/` too and match `/**/` glob variants.
3. CI and docs:
   - `action.yml` and `.github/workflows/ci.yml`: add optional `base` input (auto-detect `origin/<GITHUB_BASE_REF>` on `pull_request`) and run PR diff checks with label-gated `allow-protected`.
   - `packs/craft/swarm.md`, `src/baa/assets/templates/TRAIL.md.tmpl`, `src/baa/assets/templates/lab_TRAIL.md.tmpl`, `README.md`: mention `Owns:`, `GOAT_ACTOR`, and `--base`.
4. Unit and E2E tests covering pass and failure cases across all fixes.

## Verification

- `ruff check .`
- `pyright`
- `tach check`
- `pytest -q`
- `python skills/goat-trail/scripts/baa.py status`
- `python skills/goat-trail/scripts/baa.py check`
