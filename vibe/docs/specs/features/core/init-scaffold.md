# Feature Spec: Init Scaffold (`vibe init`)

- **ADRs:** [v0.3 Profiles and Control Modes](../../../adrs/2026-12-24-v0-3-profiles-and-control-modes.md), [v0.3 Minimal Init Standards, Operational Rules, and Opt-In Catalog](../../../adrs/2026-12-24-v0-3-minimal-init-stds-and-catalog.md)
- **Standards:** [text-style.md](../../../stds/text-style.md), [testing.md](../../../stds/testing.md)

## Contract

`vibe init` scaffolds a clean Vibe `0.3.0` repository layout without external dependencies using two orthogonal axes:

- **Flags:** `--profile {prod,lab}` (default `prod`), `--mode {cruise,guided,strict}` (default `guided`), `--reviewer {human,agent,both}` (default `both` for `guided`/`strict`, `agent` for `cruise`), plus `--local`, `--dry-run`, and `--force`.
- **Shared backbone (both profiles):** `vibe/{config.toml,.gitignore,RULES.md,PROCESS.md,TERMS.md}`, `vibe/docs/{stds/_template.md,adrs,rfcs/{open,promoted,rejected}}/`, `vibe/tools/checks/`, `vibe/tmp/{logs,cache}/`, plus root `README.md`, managed-fence `AGENTS.md`, and `.githooks/pre-commit` (`0755` on POSIX) outside `--local`.
- **`prod` profile layout:** Adds `vibe/docs/specs/{releases,features/core}/` and `vibe/works/{build,debug}/`.
- **`lab` profile layout:** Adds `vibe/docs/briefs/`, `vibe/refs/{surveys,papers,sources.bib,pdfs/}` (`refs/pdfs/` added to `vibe/.gitignore`), and `vibe/works/{survey,lab,deliver}/`. Optional topic playbooks and checks are pulled on demand from `catalog/{stds,checks}/` with zero hard links from `RULES.md` or `PROCESS.md`.
- **Composable snippet rendering:** Renders `vibe/RULES.md` and `vibe/PROCESS.md` by composing reusable `mode_*` and `reviewer_*` snippets instead of duplicating a 3x3 matrix, keeping output within `[budgets]`.
- **`strict` protection defaults:** Adds `vibe/PROCESS.md` (and approved specs/briefs paths as configured) to `[protected].files`.
- **Git hooks:** In a git repo (default mode), sets `core.hooksPath=.githooks` unless an existing hook config conflicts (preserved unless `--force`).
- **Local mode (`--local`):** Requires a git repo. Writes strictly inside `vibe/`, adds `vibe/` to git `info/exclude`, leaves root `AGENTS.md`, `README.md`, `.gitignore`, and git hooks untouched.
- **Dry run (`--dry-run`):** Validates paths, fence markers, and conflicts without writing files or modifying git config.
- **Force (`--force`):** Overwrites existing scaffolded files and updates conflicting `core.hooksPath` (still validates managed fence markers in `AGENTS.md`).
- **Safety:** Refuses filesystem root, user home directory, symlinks/reparse points, non-directory conflicts, and hardlinked local targets with exit `2`. Writes files atomically with LF line endings.

## Acceptance Criteria

- Default `vibe init` on an empty git repo scaffolds the `prod`/`guided`/`both` layout, sets `core.hooksPath=.githooks`, and exits `0`.
- `vibe init --profile lab` scaffolds `docs/briefs/`, `refs/{surveys,papers,sources.bib,pdfs/}` (with `refs/pdfs/` gitignored), and `works/{survey,lab,deliver}/`.
- `--mode` and `--reviewer` compose `mode_*` and `reviewer_*` snippets into `RULES.md` and `PROCESS.md` within configured line/byte budgets; `cruise` defaults `reviewer` to `agent` and keeps human-approved commits.
- `vibe init --local` leaves zero untracked files outside `vibe/` and appends `vibe/` to `info/exclude` idempotently.
- `vibe init --dry-run` produces zero filesystem or git-config mutations.
- Existing files and conflicting hooks are preserved unless `--force` is passed.
- Initializing home/root directories, non-git dirs with `--local`, invalid enum options, or broken `AGENTS.md` fences returns exit `2`.
