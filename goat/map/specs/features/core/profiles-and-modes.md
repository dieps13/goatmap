# Feature Spec: Profiles and Control Modes

- **ADRs:** [v0.3 Profiles and Control Modes](../../../adrs/2026-12-24-v0-3-profiles-and-control-modes.md), [v0.3 Lab Briefs and Unified Refs Layout](../../../adrs/2026-12-24-v0-3-lab-briefs-and-unified-refs.md), [v0.3 Minimal Init Standards, Operational Rules, and Opt-In Catalog](../../../adrs/2026-12-24-v0-3-minimal-init-stds-and-catalog.md), [Composable Capabilities and `rnd` Preset](../../../adrs/2026-12-29-composable-capabilities-and-rnd-preset.md)
- **Standards:** [text-style.md](../../../../craft/text-style.md), [testing.md](../../../../craft/testing.md)

## Contract

Goatmap configures two orthogonal axes plus `[capabilities]` in `goat/config.toml` (`version = 2`):

```toml
version = 2
profile = "prod"
mode = "guided"
reviewer = "both"
```

### Domain Presets (`profile`) and Orthogonal `[capabilities]`

Allowed presets: `"prod"` (default), `"lab"`, `"rnd"`.

```toml
[capabilities]
specs = true        # goat/map/specs/ + default build track
briefs = false      # goat/map/briefs/ + default lab, deliver tracks
literature = false  # literature/{sources.bib,archive/,findings/} + default survey track
```

- **`prod`:** `specs=true, briefs=false, literature=false` (`build`, `debug`).
- **`lab`:** `specs=false, briefs=true, literature=true` (`lab`, `deliver`, `survey`, `debug`).
- **`rnd`:** `specs=true, briefs=true, literature=true` (`build`, `lab`, `deliver`, `survey`, `debug`).
- **`--with <caps>`:** Overrides preset capability booleans without priority ambiguity.
- Default `literature/` scaffolds `sources.bib`, gitignored `archive/` (supporting optional topic subfolders), and flat `findings/` (`literature/surveys/` is no longer scaffolded by default).
- **Recommended external layout (non-invasive):** Keep `src/<pkg>/`, one-way `experiments/`, `scripts/`, `notebooks/ -> src/`, `configs/`, `data/{raw,processed}/`, and `artifacts/`.

### Control Modes (`mode`)

Allowed values: `"cruise"`, `"guided"` (default), `"strict"`.

- **`cruise`:** Zero mid-flight approval gates; agent chooses design, builds, verifies, and reports gaps. Keeps the non-negotiable safety floor (`safety`, `camp-guard`, no destructive git commands, no faked green results) and defaults to human-approved commits (no automatic `git commit`).
- **`guided`:** 2-Gate Batch Autonomy (Gate 1 batch alignment -> autonomous parallel waves -> Gate 2 review and commit approval).
- **`strict`:** Tight governance locks, expanded `[protected].files` (including `goat/TRAIL.md` and approved specs/briefs), and explicit verification evidence required before closeout.

### Opt-In Branch/Tag Guard (`[git]`)

Optional `[git]` table in `goat/config.toml` (defaults preserve backwards compatibility when omitted):

```toml
[git]
protect_branches = []
protect_after_tag = ""
```

- `protect_branches`: branch names guarded by `branch-guard` (default `[]`; enabled via `baa init --protect-main` or explicit config). Blocks uncommitted working-tree or index changes (`dirty > 0`) on listed branches while allowing clean checkouts (such as CI runs on `main` or fresh clones) to pass.
- `protect_after_tag`: optional git tag glob pattern (default `""`); when non-empty, `branch-guard` activates only after at least one git tag matches the pattern.
- `--allow-main` / `GOAT_ALLOW_MAIN=1` bypasses `branch-guard` for an explicitly authorized commit or check.

### Reviewers (`reviewer`)

Allowed values: `"human"`, `"agent"`, `"both"`. Default is `"both"` for `guided`/`strict` and `"agent"` for `cruise`.

- **`human`:** Human reviews outputs directly.
- **`agent`:** Independent fresh-context verifier agent reviews contract compliance, diff, callers, and fresh tool output before handoff.
- **`both`:** Verifier agent runs technical/safety review first; human approves direction, product fit, or research conclusions.

### Composable Policy Snippets

`LAWS.md` and `TRAIL.md` are composed from reusable `mode_*` and `reviewer_*` snippets rather than a duplicated 3x3 template matrix, staying within `[budgets]` line and byte caps.

## Acceptance Criteria

- `goat/config.toml` validates `profile` (`prod`/`lab`/`rnd`), `[capabilities]` (`specs`, `briefs`, `literature`), `mode` (`cruise`/`guided`/`strict`), and `reviewer` (`human`/`agent`/`both`); invalid values exit `2`.
- Default values (`profile = "prod"`, `mode = "guided"`, `reviewer = "both"`; `"agent"` when `mode = "cruise"` and `reviewer` omitted) apply cleanly on init and config load.
- `lab` profile keeps `literature/archive/` gitignored and treats `literature/sources.bib` as the sole citation registry.
- `cruise` mode retains `safety`, `camp-guard`, non-destructive git rules, and human-approved commit default.
- Composed `LAWS.md` and `TRAIL.md` satisfy `[budgets]` across all `profile` x `mode` x `reviewer` combinations.
