# ADR: Plugin-First Distribution, GitHub Action, and Opt-In Hooks

- **Date:** 2026-12-29
- **Status:** Accepted
- **Related Specs:** `goat/map/specs/features/core/cli-contract.md`, `goat/map/specs/features/core/goat-scout.md`

## Context

Goatmap's runtime package (`src/goatmap/`) already depends strictly on Python `>= 3.11` stdlib. Publishing to PyPI introduced version-sync friction against GitHub tags, blocked short project names, and required users to run a separate `pip install` step alongside installing the agent plugin. In addition, installing `.githooks/pre-commit` by default emitted noisy `hooks-not-configured` warnings in repositories that enforce checks only via agents and GitHub Actions CI.

## Decision

1. **Plugin-first script layout (`skills/*/scripts/`):**
   - Add `skills/goat-trail/scripts/baa.py` as a zero-dependency stdlib launcher that resolves `../../../src/goatmap/` when present in the plugin repo (or falls back to an installed `goatmap` package), exiting `2` with an ASCII `[ERR]` message and `fix:` hint if neither is available.
   - Move `skills/goat-scout/scout.py` to `skills/goat-scout/scripts/scout.py` so both skills follow the standard Agent Skills `SKILL.md` + `scripts/` + `references/` layout.
2. **Composite GitHub Action (`action.yml`):**
   - Provide a root `action.yml` that runs `skills/goat-trail/scripts/baa.py` for `check` and `status` in downstream CI without PyPI or `pip install`.
3. **Stop PyPI publishing:**
   - Remove `.github/workflows/publish.yml` and treat GitHub tags (`vX.Y.Z`) as the single source of truth for releases. Keep `pyproject.toml` for local development (`ruff`, `pyright`, `tach`, `pytest`) and optional `pip install git+...` / `uvx --from git+...` usage.
4. **Opt-in pre-commit hooks (`baa init --hooks`):**
   - `baa init` no longer scaffolds `.githooks/pre-commit` or sets `core.hooksPath` by default, and default `[protected].files` omits `.githooks/*` unless `--hooks` is passed.
   - `baa status` reports `hooks` as `pass` when `.githooks/pre-commit` is absent, and emits `hooks-not-configured` only when `.githooks/pre-commit` exists without `core.hooksPath` pointing to `.githooks`.

## Consequences

- Agents and downstream CI need zero PyPI packages or `pip`/`uv` installs when using the plugin repo or `action.yml`.
- Keeping `src/goatmap/` as the single source of truth avoids duplicating source code or committing binary `.pyz` bundles into `skills/goat-trail/`.
- Copying `skills/goat-trail/` alone without `src/` intentionally requires an installed `goatmap` package (exiting `2` cleanly otherwise).
- Existing repositories that already scaffolded `.githooks/pre-commit` (including this repo) keep working unchanged.
