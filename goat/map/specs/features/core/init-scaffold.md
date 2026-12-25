# Feature Spec: Init Scaffold (`gmap init`)

- **ADRs:** [v0.3 Profiles and Control Modes](../../../adrs/2026-12-24-v0-3-profiles-and-control-modes.md), [v0.3 Minimal Init Standards, Operational Rules, and Opt-In Catalog](../../../adrs/2026-12-24-v0-3-minimal-init-stds-and-catalog.md)
- **Standards:** [text-style.md](../../../stds/text-style.md), [testing.md](../../../stds/testing.md)

## Contract

`gmap init` scaffolds a clean GoatMap `0.3.1` repository layout without external dependencies using two orthogonal axes:

- **Flags:** `--profile {prod,lab}` (default `prod`), `--mode {cruise,guided,strict}` (default `guided`), `--reviewer {human,agent,both}` (default `both` for `guided`/`strict`, `agent` for `cruise`), plus `--local`, `--dry-run`, and `--force`.
- **Shared backbone (both profiles):** Root `LAWS.md`, `TRAIL.md`, `LEGEND.md`, `README.md`, managed-fence `AGENTS.md`, and `.githooks/pre-commit` (`0755` on POSIX) outside `--local`, plus `goat/{config.toml,.gitignore}`, `goat/map/{stds/_template.md,adrs,rfcs/{open,promoted,rejected}}/`, `goat/gear/`, and `goat/camp/{logs,cache}/`.
- **`prod` profile layout:** Adds `goat/map/specs/{releases,features/core}/` and `goat/tracks/{build,debug}/`.
- **`lab` profile layout:** Adds `goat/map/briefs/`, `literature/{surveys,papers,sources.bib,pdfs/}` (`archive/` added to `goat/.gitignore`), and `goat/tracks/{survey,lab,deliver}/`. Optional topic playbooks and checks are pulled on demand from `catalog/{stds,checks}/` with zero hard links from `LAWS.md` or `TRAIL.md`.
- **Composable snippet rendering:** Renders `LAWS.md` and `TRAIL.md` (or `goat/LAWS.md` and `goat/TRAIL.md` in `--local`) by composing reusable `mode_*` and `reviewer_*` snippets instead of duplicating a 3x3 matrix, keeping output within `[budgets]`.
- **`strict` protection defaults:** Adds `TRAIL.md` (`goat/TRAIL.md` in `--local`; plus approved specs/briefs paths as configured) to `[protected].files`.
- **Git hooks:** In a git repo (default mode), sets `core.hooksPath=.githooks` unless an existing hook config conflicts (preserved unless `--force`).
- **Local mode (`--local`):** Requires a git repo. Writes strictly inside `goat/` (including `goat/{LAWS,TRAIL,LEGEND}.md`), adds `goat/` to git `info/exclude`, leaves root `AGENTS.md`, `README.md`, `LAWS.md`, `TRAIL.md`, `LEGEND.md`, `.gitignore`, and git hooks untouched.
- **Dry run (`--dry-run`):** Validates paths, fence markers, and conflicts without writing files or modifying git config.
- **Force (`--force`):** Overwrites existing scaffolded files and updates conflicting `core.hooksPath` (still validates managed fence markers in `AGENTS.md`).
- **Safety:** Refuses filesystem root, user home directory, symlinks/reparse points, non-directory conflicts, and hardlinked local targets with exit `2`. Writes files atomically with LF line endings.

## Acceptance Criteria

- Default `gmap init` on an empty git repo scaffolds the `prod`/`guided`/`both` layout, sets `core.hooksPath=.githooks`, and exits `0`.
- `gmap init --profile lab` scaffolds `map/briefs/`, `literature/{surveys,findings,sources.bib,archive/}` (with `archive/` gitignored), and `tracks/{survey,lab,deliver}/`.
- `--mode` and `--reviewer` compose `mode_*` and `reviewer_*` snippets into `LAWS.md` and `TRAIL.md` within configured line/byte budgets; `cruise` defaults `reviewer` to `agent` and keeps human-approved commits.
- `gmap init --local` leaves zero untracked files outside `goat/` and appends `goat/` to `info/exclude` idempotently.
- `gmap init --dry-run` produces zero filesystem or git-config mutations.
- Existing files and conflicting hooks are preserved unless `--force` is passed.
- Initializing home/root directories, non-git dirs with `--local`, invalid enum options, or broken `AGENTS.md` fences returns exit `2`.
