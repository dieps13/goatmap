# Feature Spec: Profiles and Control Modes

- **ADRs:** [v0.3 Profiles and Control Modes](../../../adrs/2026-12-24-v0-3-profiles-and-control-modes.md), [v0.3 Lab Briefs and Unified Refs Layout](../../../adrs/2026-12-24-v0-3-lab-briefs-and-unified-refs.md), [v0.3 Minimal Init Standards, Operational Rules, and Opt-In Catalog](../../../adrs/2026-12-24-v0-3-minimal-init-stds-and-catalog.md)
- **Standards:** [text-style.md](../../../../craft/text-style.md), [testing.md](../../../../craft/testing.md)

## Contract

Goatmap `0.4.0` configures two orthogonal axes in `goat/config.toml` (`version = 2`):

```toml
version = 2
profile = "prod"
mode = "guided"
reviewer = "both"
```

### Domain Profiles (`profile`)

Allowed values: `"prod"` (default), `"lab"`.

- **`prod`:** Software delivery layout with `goat/map/specs/{releases,features/core}/` and `goat/tracks/{build,debug}/`.
- **`lab`:** Academic research and applied R&D layout with:
  - `goat/map/briefs/` for research briefs (either a single `<slug>.md` file, modular full-name files such as `problem-statement.md`, `research-questions.md`, `hypotheses.md`, and `methodology.md`, or per-study subfolders `goat/map/briefs/<study>/`).
  - `literature/surveys/` for synthesis matrices comparing papers.
  - `literature/findings/` for atomic leaf paper notes (`<citekey>.md`, zero outbound links, `<= 80` lines recommended).
  - `literature/sources.bib` (tracked single-source BibTeX registry) and `literature/archive/` (gitignored full-text PDFs named `YYYY_FirstAuthor_ShortTitle.pdf`).
  - `goat/tracks/{survey,lab,deliver}/` for log-driven surveys, hypothesis-driven experiments, and deliverables (overridable via `[tracks]`).
- **Recommended external `lab` layout (non-invasive):** Keep `src/<pkg>/` (reusable core with smoke tests), `scripts/` (runnable Python drivers) and `notebooks/` (`.ipynb` exploration/plotting, outputs stripped; both one-way into `src/`), `configs/`, `data/{raw,processed}/` (read-only `raw/`, tracked `data/manifest.json`), `artifacts/` (gitignored outputs), and optional `paper/`.
- **Transition:** Both profiles share root `README.md` and `AGENTS.md`, plus `goat/{config.toml,.gitignore,LAWS.md,TRAIL.md,LEGEND.md}`, `goat/craft/_template.md`, `goat/map/{adrs,rfcs}/`, `goat/gear/`, and `goat/camp/`. Optional craft playbooks and repo checks live in `packs/{craft,checks}/` so teams adopt only what they need. A mature `lab` repo transitions to `prod` by updating `profile = "prod"` in `goat/config.toml`.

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

- `goat/config.toml` validates `profile` (`prod`/`lab`), `mode` (`cruise`/`guided`/`strict`), and `reviewer` (`human`/`agent`/`both`); invalid values exit `2`.
- Default values (`profile = "prod"`, `mode = "guided"`, `reviewer = "both"`; `"agent"` when `mode = "cruise"` and `reviewer` omitted) apply cleanly on init and config load.
- `lab` profile keeps `literature/archive/` gitignored and treats `literature/sources.bib` as the sole citation registry.
- `cruise` mode retains `safety`, `camp-guard`, non-destructive git rules, and human-approved commit default.
- Composed `LAWS.md` and `TRAIL.md` satisfy `[budgets]` across all `profile` x `mode` x `reviewer` combinations.
