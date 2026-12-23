# SPEC: Zero-Tracked-File Local Attach Mode (`vibe init --local`)

- **Status:** Accepted
- **Release:** [v0.2](../../releases/v0-2.md)
- **ADR:** [2026-12-23 Multi-Slice DAG, Local Attach, and Map](../../../decisions/2026-12-23-v0-2-dag-local-attach-and-map.md)

## Scope

### In Scope
- Configuration fallback in `load_config(repo_root)` from root `vibe.toml` to `.vibe/vibe.toml`.
- `vibe init --local` flag scaffolding strictly inside `.vibe/` and registering `.vibe/` in worktree-safe `git rev-parse --git-path info/exclude`.
- Non-destructive hook conflict guard on `vibe init --install-hooks` when `core.hooksPath` or `<git-dir>/hooks/pre-commit` is already configured.

### Out of Scope
- Deleting or migrating existing tracked root `vibe.toml` / `AGENTS.md` files automatically.
- Modifying global git config (`~/.gitconfig`) or user shell profiles.
- Modifying existing `.husky/` scripts automatically.

## Contract

- **Config resolution order (`load_config`):**
  1. Check `<repo>/vibe.toml` first; if present, load it (even if `.vibe/vibe.toml` also exists).
  2. If `<repo>/vibe.toml` is absent, check `<repo>/.vibe/vibe.toml`; if present, load it.
  3. If neither exists, raise `ConfigNotFoundError` (`exit 1`).
  4. Symlink, junction, hardlink, directory, UTF-16/UTF-32 BOM, and malformed TOML checks apply identically to `.vibe/vibe.toml` (`exit 2`).
  5. `vibe doctor` MUST report the resolved active config path (`vibe.toml` or `.vibe/vibe.toml`).
- **`vibe init --local` behavior:**
  - MUST run inside a git repository (`exit 2` with `GitError` otherwise).
  - MUST reject `--local` combined with `--with-docs` or `--install-hooks` (`exit 2` usage error).
  - MUST scaffold strictly inside `.vibe/`: `.vibe/vibe.toml` (user-owned, excluded from `.vibe/manifest.json`), `.vibe/.gitignore`, and `.vibe/manifest.json`.
  - MUST NOT create or modify root `AGENTS.md`, root `vibe.toml`, `.githooks/`, or tracked `.gitignore`.
  - MUST resolve the local exclude file via `git rev-parse --git-path info/exclude` (worktree-safe; never assume `<repo>/.git/info/exclude`), refuse symlinks/junctions/hardlinks, and append `.vibe/` idempotently (preserving existing entries and LF newlines) unless `--dry-run` is set.
  - MUST emit a `[SKIP]` note showing a one-line `vibe check --stage fast` command for optional manual hook integration without modifying `core.hooksPath` or `<git-dir>/hooks/pre-commit`.
  - After running `vibe init --local` on a clean git repository, `git status --porcelain` MUST remain empty.
- **Non-destructive hook guard (`vibe init --install-hooks`):**
  - Inspect `core.hooksPath` and `<git-dir>/hooks/pre-commit` (resolved via `git rev-parse --git-path hooks/pre-commit`).
  - If `core.hooksPath` is already set to a value other than `.githooks` (for example `.husky`), OR if `core.hooksPath` is unset and `<git-dir>/hooks/pre-commit` already exists as a file:
    - Without `--force`: refuse to overwrite, leave git config and existing hooks untouched, emit `[FAIL]` rule `hooks-conflict` with a one-line `vibe check --stage fast` integration snippet, and exit `1`.
    - With `--force`: proceed to set `core.hooksPath` to `.githooks` (never deleting the existing hook directory/file).
  - If `core.hooksPath` is already `.githooks`, succeed idempotently (`exit 0`).

## Invariants & Failure Modes

- `--dry-run` with `--local` MUST NOT write files under `.vibe/` or modify `info/exclude`.
- Refuses initializing inside home directory or filesystem root (`SafetyError`, `exit 2`).
- Preserves existing linked-worktree compatibility: `git rev-parse --git-path info/exclude` writes to the shared common git dir or worktree-appropriate exclude path without touching `.git` as a hardcoded directory assumption.
- Rejects hardlinks/symlinks when reading/updating `info/exclude` (`SafetyError`, `exit 2`).

## Verification Matrix

| Case | Input / Scenario | Expected Exit | Expected Behavior |
| :--- | :--- | :---: | :--- |
| Good | `vibe init --local` on clean git repo (or linked worktree) | `0` | Creates `.vibe/{vibe.toml,.gitignore,manifest.json}`, appends `.vibe/` to `info/exclude`, `git status --porcelain` empty |
| Good | Re-run `vibe init --local` | `0` | Idempotent; `.vibe/` appears once in `info/exclude`, user edits in `.vibe/vibe.toml` preserved |
| Good | `vibe doctor` when only `.vibe/vibe.toml` exists | `0` | Loads `.vibe/vibe.toml` and passes |
| Bad | `vibe init --install-hooks` when `core.hooksPath=.husky` or `.git/hooks/pre-commit` exists | `1` | Emits `hooks-conflict` with `vibe check --stage fast` snippet; leaves hooks untouched |
| Error | `vibe init --local --with-docs`, `vibe init --local --install-hooks`, or `--local` outside git repo | `2` | Fails closed without creating files |
| Error | Symlink/hardlink on `info/exclude` or malformed `.vibe/vibe.toml` | `2` | Fails closed with `SafetyError` or `ConfigError` |

## Acceptance Criteria

- [x] `load_config` prefers root `vibe.toml`, falls back to `.vibe/vibe.toml`, and raises `ConfigNotFoundError` when neither exists.
- [x] `vibe init --local` leaves `git status --porcelain` empty in both normal repos and linked git worktrees while refusing `--with-docs` and `--install-hooks`.
- [x] `vibe init --install-hooks` blocks silent overwrite of existing `core.hooksPath` or `hooks/pre-commit` unless `--force` is set.

Note: Core config fallback, `run_init(..., local=True)`, and the hook conflict guard land in Slice 2; CLI `--local` flag wiring in `vibe.cli` and `vibe doctor` active config reporting land in Slice 4.
