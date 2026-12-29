# ADR: Pure Plugin-First Distribution and Composable Capabilities Config

- **Status:** Accepted
- **Date:** 2026-12-30
- **Supersedes:** [v0.3 Profiles and Control Modes](2026-12-24-v0-3-profiles-and-control-modes.md), [Composable Capabilities and `rnd` Preset](2026-12-29-composable-capabilities-and-rnd-preset.md), [Plugin-First Distribution and Opt-In Hooks](2026-12-29-plugin-first-distribution-and-opt-in-hooks.md)

## Context

After retiring PyPI publishing in favor of agent plugins and a composite GitHub Action, two layers of legacy CLI/PyPI design remained:

1. Packaging metadata (`[build-system]`, `[project.scripts]`, `hatchling`, `baa.exe`, `uvx`/`pip install git+...`, and `init --hooks`) still advertised manual Python package installation and created two entry points instead of one.
2. `goat/config.toml` still carried `profile` (`prod`/`lab`/`rnd`), `mode`, and `reviewer` labels even though zero runtime gates read them after `[capabilities]` became the actual mechanism controlling DAG rules, scaffolding, and default tracks.

Keeping both `profile` presets and `[capabilities]` also forced hybrid repositories to juggle redundant terminology (`rnd`) and risked silent drift when a repository enabled or disabled capabilities after initialization.

## Decision

1. **Remove Python package build metadata and manual CLI installation surfaces:**
   - Trim `pyproject.toml` to dev tool configuration only (`[dependency-groups]`, `[tool.ruff]`, `[tool.pyright]` with `extraPaths = ["src"]`, `[tool.pytest.ini_options]`).
   - Drop `[build-system]`, `[project]`, `[project.scripts]`, `[tool.hatch.*]`, `uvx`/`pip install git+...` instructions, and `baa init --hooks` (plus `githooks_pre-commit.tmpl`).
   - Route local dev, internal CI, pre-commit, plugin agents, and `action.yml` through one entry point: `python skills/goat-trail/scripts/baa.py`.
   - Expand `goat/gear/02_zero_runtime_deps.py` to forbid `[build-system]`, non-empty `project.dependencies`, `project.scripts`, and third-party imports under `src/goatmap/` and `skills/`.
2. **Drop `profile` and dead config labels from `goat/config.toml`:**
   - Remove `--profile`, `ProfileName`, `default_capabilities_for_profile`, `default_tracks_for_profile`, and root keys `profile`, `mode`, and `reviewer` from `goat/config.toml` (rejected as unknown keys).
   - Keep `[capabilities]` (`specs`, `briefs`, `literature`) as the single domain truth; allow `--with none` for core-only repositories (`debug` log track only) and default omitted `[capabilities]` to `specs = true, briefs = false, literature = false`.
   - Keep `--mode` and `--reviewer` strictly as init-time rendering arguments for `LAWS.md`, `TRAIL.md`, and initial `[protected].files`.
   - Emit minimal generated `goat/config.toml` containing only `version = 2`, `[capabilities]`, `[protected]`, optional `[git]`, and `[commands]` (leaving `[budgets]`, `[dag]`, `[camp]`, and `[tracks]` optional overrides with derived defaults).
3. **Reframe `README.md` and skill references as Plugin-First:**
   - Lead with installing the plugin, talking to the agent, and optional GitHub Actions CI (`uses: dieps13/goatmap@v0.7.0`); move `scripts/baa.py` details to a compact reference section at the bottom.
   - Keep package name `goatmap` and version `0.7.0` unchanged during this cleanup batch.

## Consequences

- Every user, agent, CI workflow, and local check uses the same zero-dependency launcher (`skills/goat-trail/scripts/baa.py`).
- `goat/config.toml` holds only runtime-effective configuration, eliminating label drift between `profile`/`mode`/`reviewer` and actual rules or capabilities.
- Legacy `goat/config.toml` files containing `profile`, `mode`, or `reviewer` must remove those three keys and declare `[capabilities]` explicitly.
