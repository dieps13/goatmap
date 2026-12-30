# Feature Spec: Capabilities and Init-Time Control Modes

- **ADRs:** [Pure Plugin-First Distribution and Composable Capabilities Config](../../../adrs/2026-12-30-pure-plugin-and-capabilities-config.md), [v0.3 Lab Briefs and Unified Refs Layout](../../../adrs/2026-12-24-v0-3-lab-briefs-and-unified-refs.md), [v0.3 Minimal Init Standards, Operational Rules, and Opt-In Catalog](../../../adrs/2026-12-24-v0-3-minimal-init-stds-and-catalog.md)
- **Standards:** [text-style.md](../../../../craft/text-style.md), [testing.md](../../../../craft/testing.md)

## Contract

Show Me The Goat uses a single runtime-effective `goat/config.toml` with zero dead preset or mode labels:

```toml
[capabilities]
specs = true
briefs = false
literature = false

[protected]
files = ["goat/config.toml", "goat/LAWS.md"]

[commands]
fast = []
full = []
```

### Composable `[capabilities]`

```toml
[capabilities]
specs = true        # goat/map/specs/ + default build track
briefs = false      # goat/map/briefs/ + default lab, deliver tracks
literature = false  # literature/{sources.bib,archive/,findings/} + default survey track
```

- When `[capabilities]` is omitted, defaults are `specs = true`, `briefs = false`, `literature = false`.
- `version` is omitted by default; optional `version = 2` remains accepted for backwards compatibility, while any other value exits `2`.
- Every configuration includes the core backbone (`LAWS.md`, `TRAIL.md`, `LEGEND.md`, `adrs/`, `rfcs/`, `craft/`, `gear/`, `camp/`, and the `debug` log track).
- `--with <caps>` selects any subset of `specs,briefs,literature` (or `none` for core-only).
- Default `literature/` scaffolds `sources.bib`, gitignored `archive/` (supporting optional topic subfolders), and flat `findings/` (`literature/surveys/` is no longer scaffolded by default).
- Optional overrides (`[budgets]`, `[dag]`, `[camp]`, `[tracks]`, `[git]`) remain supported when explicitly declared and fall back to derived defaults when omitted.
- Legacy root keys `profile`, `mode`, and `reviewer` are rejected as unknown keys in `goat/config.toml`.
- **Recommended external layout (non-invasive):** Keep `src/<pkg>/`, one-way `experiments/`, `scripts/`, `notebooks/ -> src/`, `configs/`, `data/{raw,processed}/`, and `artifacts/`.

### Init-Time Control Modes (`--mode`) and Reviewers (`--reviewer`)

Used strictly during `baa init` to render `goat/LAWS.md`, `goat/TRAIL.md`, and initial `[protected].files`:

- **`cruise`:** Zero mid-flight approval gates; keeps the non-negotiable safety floor (`safety`, `camp-guard`, no destructive git commands, no faked green results) and defaults to human-approved commits. Default `[protected].files`: `["goat/config.toml"]`.
- **`guided` (default):** 2-Gate Batch Autonomy (Gate 1 batch alignment -> autonomous waves -> Gate 2 review and commit approval). Default `[protected].files`: `["goat/config.toml", "goat/LAWS.md"]`.
- **`strict`:** Tight governance locks, expanding default `[protected].files` to include `goat/TRAIL.md`.
- **Reviewers (`human`, `agent`, `both`):** Default is `both` for `guided`/`strict` and `agent` for `cruise`.

### Opt-In Branch/Tag Guard (`[git]`)

Optional `[git]` table in `goat/config.toml`:

```toml
[git]
protect_branches = []
protect_after_tag = ""
```

- `protect_branches`: branch names guarded by `branch-guard` (default `[]`; enabled via `baa init --protect-main` or explicit config). Blocks uncommitted working-tree or index changes (`dirty > 0`) on listed branches while allowing clean checkouts to pass.
- `protect_after_tag`: optional git tag glob pattern (default `""`); when non-empty, `branch-guard` activates only after at least one git tag matches the pattern.
- `--allow-main` / `GOAT_ALLOW_MAIN=1` bypasses `branch-guard` for an explicitly authorized commit or check.

### Composable Policy Snippets

`LAWS.md` and `TRAIL.md` are composed from reusable `mode_*` and `reviewer_*` snippets rather than a duplicated 3x3 template matrix, staying within `[budgets]` line and byte caps.

## Acceptance Criteria

- `goat/config.toml` validates `[capabilities]` (`specs`, `briefs`, `literature`) and optional `[budgets]`, `[dag]`, `[protected]`, `[camp]`, `[tracks]`, `[git]`, and `[commands]`; unknown keys (including legacy `profile`, `mode`, `reviewer`) exit `2`.
- Default omitted `[capabilities]` yields `specs=true, briefs=false, literature=false` (`plan_tracks=("build",)`, `log_tracks=("debug",)`).
- All-false `[capabilities]` yields `plan_tracks=()`, `log_tracks=("debug",)`, `lab_tracks=()`.
- `literature` keeps `literature/archive/` gitignored and treats `literature/sources.bib` as the sole citation registry.
- Composed `LAWS.md` and `TRAIL.md` satisfy `[budgets]` across all capability x mode x reviewer combinations.
