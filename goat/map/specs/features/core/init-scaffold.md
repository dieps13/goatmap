# Feature Spec: Init Scaffold (`baa init`)

- **ADRs:** [v0.3 Profiles and Control Modes](../../../adrs/2026-12-24-v0-3-profiles-and-control-modes.md), [v0.3 Minimal Init Standards, Operational Rules, and Opt-In Catalog](../../../adrs/2026-12-24-v0-3-minimal-init-stds-and-catalog.md)
- **Standards:** [text-style.md](../../../../craft/text-style.md), [testing.md](../../../../craft/testing.md)

## Contract

`baa init` scaffolds a clean Goatmap `0.6.0` repository layout without external dependencies using two orthogonal axes:

- **Flags:** `--profile {prod,lab}` (default `prod`), `--mode {cruise,guided,strict}` (default `guided`), `--reviewer {human,agent,both}` (default `both` for `guided`/`strict`, `agent` for `cruise`), `--protect-main`, `--protect-after-tag <glob>`, plus `--local`, `--dry-run`, and `--force`.
- **Shared backbone (both profiles):** Root `README.md`, managed-fence `AGENTS.md`, and `.githooks/pre-commit` (`0755` on POSIX) outside `--local`, plus `goat/{config.toml,.gitignore,LAWS.md,TRAIL.md,LEGEND.md}`, `goat/craft/_template.md`, `goat/map/{adrs,rfcs/{threads,open,promoted,rejected}}/`, `goat/gear/`, and `goat/camp/{logs,cache}/`.
- **`prod` profile layout:** Adds `goat/map/specs/{releases,features/core}/` and `goat/tracks/{build,debug}/`.
- **`lab` profile layout:** Adds `goat/map/briefs/`, `literature/{surveys,findings,sources.bib,archive/}` (`literature/.gitignore` ignores `archive/`; under `goat/literature/` in `--local`), and `goat/tracks/{survey,lab,deliver}/`. Optional topic playbooks and checks are pulled on demand from `packs/{craft,checks}/` with zero hard links from `LAWS.md` or `TRAIL.md`.
- **Composable snippet rendering:** Renders `goat/LAWS.md` and `goat/TRAIL.md` by composing reusable `mode_*` and `reviewer_*` snippets instead of duplicating a 3x3 matrix, keeping output within `[budgets]`.
- **`strict` protection defaults:** Adds `goat/TRAIL.md` (plus approved specs/briefs paths as configured) to `[protected].files`.
- **Git hooks:** In a git repo (default mode), sets `core.hooksPath=.githooks` unless an existing hook config conflicts (preserved unless `--force`).
- **Local mode (`--local`):** Requires a git repo. Writes strictly inside `goat/`, adds `goat/` to git `info/exclude`, leaves root `AGENTS.md`, `README.md`, `.gitignore`, and git hooks untouched.
- **Dry run (`--dry-run`):** Validates paths, fence markers, and conflicts without writing files or modifying git config.
- **Force (`--force`):** Overwrites existing scaffolded files (including customized fenced `AGENTS.md` content, which is otherwise preserved and reported as skipped) and updates conflicting `core.hooksPath` (still validates managed fence markers in `AGENTS.md`).
- **Safety:** Refuses filesystem root, user home directory, symlinks/reparse points, non-directory conflicts, and hardlinked local targets with exit `2`. Writes files atomically with LF line endings.

## Acceptance Criteria

- Default `baa init` on an empty git repo scaffolds the `prod`/`guided`/`both` layout, sets `core.hooksPath=.githooks`, and exits `0`.
- `baa init --profile lab` scaffolds `map/briefs/`, `literature/{surveys,findings,sources.bib,archive/}` (with `archive/` gitignored), and `tracks/{survey,lab,deliver}/`.
- `--mode` and `--reviewer` compose `mode_*` and `reviewer_*` snippets into `LAWS.md` and `TRAIL.md` within configured line/byte budgets; `cruise` defaults `reviewer` to `agent` and keeps human-approved commits.
- `baa init --local` leaves zero untracked files outside `goat/` and appends `goat/` to `info/exclude` idempotently.
- `baa init --dry-run` produces zero filesystem or git-config mutations.
- Existing files, customized fenced `AGENTS.md` content, and conflicting hooks are preserved (with `init-skipped-existing` / `hooks-conflict` reported) unless `--force` is passed; missing fence markers are appended when absent.
- Initializing home/root directories, non-git dirs with `--local`, invalid enum options, or broken `AGENTS.md` fences returns exit `2`.
