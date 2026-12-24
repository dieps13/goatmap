# Feature Spec: Init Scaffold (`vibe init`)

- **ADR:** [v2 Markdown Context OS and Minimal 3-Command CLI](../../../adrs/2026-12-24-v2-markdown-context-os-and-minimal-cli.md)
- **Standards:** [text-style.md](../../../stds/text-style.md), [testing.md](../../../stds/testing.md)

## Contract

`vibe init` scaffolds a clean Vibe v2 repository layout without external dependencies:

- **Default mode:** Creates `vibe/` directories (`docs/{stds,specs/{releases,features/core},adrs,rfcs/{open,promoted,rejected}}`, `works/{build,debug}`, `tools/checks`, `tmp/{logs,cache}`), renders starter `vibe/` docs, `vibe/config.toml`, `vibe/.gitignore`, `README.md`, managed-fence `AGENTS.md`, and `.githooks/pre-commit` (`0755` on POSIX). In a git repo, sets `core.hooksPath=.githooks` unless an existing hook config conflicts (preserved unless `--force`).
- **Local mode (`--local`):** Requires a git repo. Writes strictly inside `vibe/`, adds `vibe/` to git `info/exclude`, leaves root `AGENTS.md`, `README.md`, `.gitignore`, and git hooks untouched.
- **Dry run (`--dry-run`):** Validates paths, fence markers, and conflicts without writing files or modifying git config.
- **Force (`--force`):** Overwrites existing scaffolded files and updates conflicting `core.hooksPath` (still validates managed fence markers in `AGENTS.md`).
- **Safety:** Refuses filesystem root, user home directory, symlinks/reparse points, non-directory conflicts, and hardlinked local targets with exit `2`. Writes files atomically with LF line endings.

## Acceptance Criteria

- Default `vibe init` on an empty git repo scaffolds the full layout, sets `core.hooksPath=.githooks`, and exits `0`.
- `vibe init --local` leaves zero untracked files outside `vibe/` and appends `vibe/` to `info/exclude` idempotently.
- `vibe init --dry-run` produces zero filesystem or git-config mutations.
- Existing files and conflicting hooks are preserved unless `--force` is passed.
- Initializing home/root directories, non-git dirs with `--local`, or broken `AGENTS.md` fences returns exit `2`.
