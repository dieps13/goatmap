# Feature Spec: Init Scaffold (`baa init`)

- **ADRs:** [Pure Plugin-First Distribution and Composable Capabilities Config](../../../adrs/2026-12-30-pure-plugin-and-capabilities-config.md), [v0.3 Minimal Init Standards, Operational Rules, and Opt-In Catalog](../../../adrs/2026-12-24-v0-3-minimal-init-stds-and-catalog.md)
- **Standards:** [text-style.md](../../../../craft/text-style.md), [testing.md](../../../../craft/testing.md)

## Contract

`baa init` scaffolds a clean Show Me The Goat repository layout without external dependencies using composable `[capabilities]` and init-time policy options:

- **Flags:** `--with <caps>` (comma-separated `specs,briefs,literature` or `none`; default `specs`), `--mode {cruise,guided,strict}` (default `guided`), `--reviewer {human,agent,both}` (default `both` for `guided`/`strict`, `agent` for `cruise`), `--protect-main`, `--protect-after-tag <glob>`, plus `--local`, `--dry-run`, and `--force`.
- **Shared backbone (every repo):** Root `README.md` and managed-fence `AGENTS.md` outside `--local`, `goat/{config.toml,.gitignore,LAWS.md,TRAIL.md,LEGEND.md}`, `goat/craft/_template.md`, `goat/map/{adrs,rfcs/{threads,open,promoted,rejected}}/`, `goat/tracks/debug/`, `goat/gear/`, and `goat/camp/{logs,cache}/`.
- **Capability layers (selected via `--with`):**
  - `specs`: adds `goat/map/specs/{releases,features}/` templates and `goat/tracks/build/`.
  - `briefs`: adds `goat/map/briefs/_template.md` and `goat/tracks/{lab,deliver}/`.
  - `literature`: adds `literature/{sources.bib,findings/_template.md,archive/}` (`literature/.gitignore` ignores `archive/`; under `goat/literature/` in `--local`) and `goat/tracks/survey/`. `literature/surveys/` is no longer scaffolded by default.
  - `none`: scaffolds the shared backbone and `goat/tracks/debug/` only.
  - Optional topic playbooks and checks are pulled on demand from `packs/{craft,checks}/` with zero hard links from `LAWS.md` or `TRAIL.md`.
- **Minimal generated config:** `goat/config.toml` writes only runtime-effective keys (`[capabilities]`, `[protected]`, optional `[git]`, and `[commands]`). Optional `version = 2` remains accepted for backwards compatibility. Init-time `--mode` and `--reviewer` render `LAWS.md`, `TRAIL.md`, and initial `[protected].files`, and are not stored in `goat/config.toml`.
- **Composable snippet rendering:** Renders `goat/LAWS.md` and `goat/TRAIL.md` by composing reusable `mode_*` and `reviewer_*` snippets, keeping output within `[budgets]`.
- **`strict` protection defaults:** Adds `goat/TRAIL.md` to `[protected].files` alongside `goat/config.toml` and `goat/LAWS.md`.
- **Local mode (`--local`):** Requires a git repo. Writes strictly inside `goat/`, adds `goat/` to git `info/exclude`, and leaves root `AGENTS.md`, `README.md`, `.gitignore`, and git hooks untouched.
- **Dry run (`--dry-run`):** Validates paths, fence markers, and conflicts without writing files or modifying git config.
- **Force (`--force`):** Overwrites existing scaffolded files (including customized fenced `AGENTS.md` content, which is otherwise preserved and reported as skipped) while still validating managed fence markers in `AGENTS.md`.
- **Oversized existing `AGENTS.md` warning:** When appending the managed fence block to an existing `AGENTS.md` pushes it over `80` lines, emits an `agents-budget-exceeded` warning so legacy instructions can be trimmed before `baa check`.
- **Safety:** Refuses filesystem root, user home directory, symlinks/reparse points, non-directory conflicts, and hardlinked local targets with exit `2`. Writes files atomically with LF line endings.

## Acceptance Criteria

- Default `baa init` on an empty git repo scaffolds the `specs` layout with `goat/tracks/build/` and `goat/tracks/debug/`, writes minimal `goat/config.toml` with no `profile`/`mode`/`reviewer` keys, leaves `.githooks/pre-commit` absent, and exits `0`.
- `baa init --with briefs,literature` scaffolds `map/briefs/`, `literature/{findings,sources.bib,archive/}` (no default `surveys/`, `archive/` gitignored), and `tracks/{survey,lab,deliver,debug}/`.
- `baa init --with specs,briefs,literature` scaffolds all three layers together; `baa init --with none` scaffolds only the backbone and `goat/tracks/debug/`.
- `--mode` and `--reviewer` compose `mode_*` and `reviewer_*` snippets into `LAWS.md` and `TRAIL.md` within configured line/byte budgets; `cruise` defaults `reviewer` to `agent` and keeps human-approved commits.
- `baa init --local` leaves zero untracked files outside `goat/` and appends `goat/` to `info/exclude` idempotently.
- `baa init --dry-run` produces zero filesystem or git-config mutations.
- Existing files and customized fenced `AGENTS.md` content are preserved (with `init-skipped-existing` reported) unless `--force` is passed; missing fence markers are appended when absent and emit `agents-budget-exceeded` when the result exceeds `80` lines.
- Initializing home/root directories, non-git dirs with `--local`, invalid `--mode`/`--reviewer`/`--with` options, or broken `AGENTS.md` fences returns exit `2`.
