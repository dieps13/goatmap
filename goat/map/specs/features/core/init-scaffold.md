# Feature Spec: Init Scaffold (`baa init`)

- **ADRs:** [v0.3 Profiles and Control Modes](../../../adrs/2026-12-24-v0-3-profiles-and-control-modes.md), [v0.3 Minimal Init Standards, Operational Rules, and Opt-In Catalog](../../../adrs/2026-12-24-v0-3-minimal-init-stds-and-catalog.md), [Composable Capabilities and `rnd` Preset](../../../adrs/2026-12-29-composable-capabilities-and-rnd-preset.md), [Plugin-First Distribution and Opt-In Hooks](../../../adrs/2026-12-29-plugin-first-distribution-and-opt-in-hooks.md)
- **Standards:** [text-style.md](../../../../craft/text-style.md), [testing.md](../../../../craft/testing.md)

## Contract

`baa init` scaffolds a clean Goatmap repository layout without external dependencies using orthogonal presets/capabilities and control axes:

- **Flags:** `--profile {prod,lab,rnd}` (default `prod`), `--with <caps>` (`specs,briefs,literature`), `--mode {cruise,guided,strict}` (default `guided`), `--reviewer {human,agent,both}` (default `both` for `guided`/`strict`, `agent` for `cruise`), `--hooks`, `--protect-main`, `--protect-after-tag <glob>`, plus `--local`, `--dry-run`, and `--force`.
- **Shared backbone (all presets):** Root `README.md` and managed-fence `AGENTS.md` outside `--local` (plus optional `.githooks/pre-commit`, `0755` on POSIX, only when `--hooks` is passed outside `--local`), `goat/{config.toml,.gitignore,LAWS.md,TRAIL.md,LEGEND.md}`, `goat/craft/_template.md`, `goat/map/{adrs,rfcs/{threads,open,promoted,rejected}}/`, `goat/tracks/debug/`, `goat/gear/`, and `goat/camp/{logs,cache}/`.
- **Capability layers (selected by `--profile` or overridden by `--with`):**
  - `specs`: adds `goat/map/specs/{releases,features}/` templates and `goat/tracks/build/`.
  - `briefs`: adds `goat/map/briefs/_template.md` and `goat/tracks/{lab,deliver}/`.
  - `literature`: adds `literature/{sources.bib,findings/_template.md,archive/}` (`literature/.gitignore` ignores `archive/`; under `goat/literature/` in `--local`) and `goat/tracks/survey/`. `literature/surveys/` is no longer scaffolded by default.
  - Presets: `prod` enables `specs`; `lab` enables `briefs` and `literature`; `rnd` enables `specs`, `briefs`, and `literature`. Optional topic playbooks and checks are pulled on demand from `packs/{craft,checks}/` with zero hard links from `LAWS.md` or `TRAIL.md`.
- **Composable snippet rendering:** Renders `goat/LAWS.md` and `goat/TRAIL.md` by composing reusable `mode_*` and `reviewer_*` snippets instead of duplicating a 3x3 matrix, keeping output within `[budgets]`.
- **`strict` protection defaults:** Adds `goat/TRAIL.md` to `[protected].files` (and adds `.githooks/*` only when `--hooks` is passed).
- **Git hooks (`--hooks`, opt-in):** Default `baa init` does not write `.githooks/pre-commit` or touch `core.hooksPath` (reporting `hooks-opt-in`). With `--hooks` in a git repo (outside `--local`), sets `core.hooksPath=.githooks` unless an existing hook config conflicts (preserved unless `--force`).
- **Local mode (`--local`):** Requires a git repo. Writes strictly inside `goat/`, adds `goat/` to git `info/exclude`, leaves root `AGENTS.md`, `README.md`, `.gitignore`, and git hooks untouched (even if `--hooks` is passed).
- **Dry run (`--dry-run`):** Validates paths, fence markers, and conflicts without writing files or modifying git config.
- **Force (`--force`):** Overwrites existing scaffolded files (including customized fenced `AGENTS.md` content, which is otherwise preserved and reported as skipped) and updates conflicting `core.hooksPath` when `--hooks` is passed (still validates managed fence markers in `AGENTS.md`).
- **Oversized existing `AGENTS.md` warning:** When appending the managed fence block to an existing `AGENTS.md` pushes it over `80` lines, emits an `agents-budget-exceeded` warning so legacy instructions can be trimmed before `baa check`.
- **Safety:** Refuses filesystem root, user home directory, symlinks/reparse points, non-directory conflicts, and hardlinked local targets with exit `2`. Writes files atomically with LF line endings.

## Acceptance Criteria

- Default `baa init` on an empty git repo scaffolds the `prod`/`guided`/`both` layout with `goat/tracks/debug/`, leaves `.githooks/pre-commit` absent and `core.hooksPath` unset, and exits `0`.
- `baa init --hooks` scaffolds `.githooks/pre-commit`, sets `core.hooksPath=.githooks`, and adds `.githooks/*` to `[protected].files`.
- `baa init --profile lab` scaffolds `map/briefs/`, `literature/{findings,sources.bib,archive/}` (no default `surveys/`, `archive/` gitignored), and `tracks/{survey,lab,deliver,debug}/`.
- `baa init --profile rnd` and `baa init --with <caps>` scaffold the exact matching capability directories, templates, `[capabilities]`, and `[tracks]` config.
- `--mode` and `--reviewer` compose `mode_*` and `reviewer_*` snippets into `LAWS.md` and `TRAIL.md` within configured line/byte budgets; `cruise` defaults `reviewer` to `agent` and keeps human-approved commits.
- `baa init --local` leaves zero untracked files outside `goat/` and appends `goat/` to `info/exclude` idempotently.
- `baa init --dry-run` produces zero filesystem or git-config mutations.
- Existing files, customized fenced `AGENTS.md` content, and conflicting hooks (under `--hooks`) are preserved (with `init-skipped-existing` / `hooks-conflict` reported) unless `--force` is passed; missing fence markers are appended when absent and emit `agents-budget-exceeded` when the result exceeds `80` lines.
- Initializing home/root directories, non-git dirs with `--local`, invalid enum or `--with` options, or broken `AGENTS.md` fences returns exit `2`.
