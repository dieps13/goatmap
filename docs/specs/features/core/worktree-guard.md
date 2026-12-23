# SPEC: Conditional Worktree & Branch Guard

- **Status:** Accepted
- **Release:** [v0.4](../../releases/v0-4.md)

## Scope

### In Scope
- Canonical linked-worktree and submodule detection in `vibe.core.worktree`.
- Conditional guard keeping small solo edits (`<= 2` dirty/untracked files) low-friction while blocking parallel, large, or concurrent edits directly on `main`/`master`.
- Worktree classification (`main`, `harness-owned`, `wip`, `scratch`), `$MAIN_ROOT`-first cleanup checks, and `BASE..HEAD` review package generation.
- Optional `worktree-guard` gate and `vibe doctor --worktree [--review-base <ref>]` CLI wiring (Slice 5).

### Out of Scope
- Automatically running `git worktree remove` or deleting user/harness branches.
- Mutating harness-owned directories (`.claude/worktrees/`, `.codex/worktrees/`, `.gemini/antigravity-cli/worktrees/`).

## Contract

Follows shared exit codes in [CLI Contract](cli-contract.md) and safety invariants in [Runtime Safety](runtime-safety.md):
- **Canonical detection:** Use `git rev-parse --path-format=absolute --git-dir --git-common-dir` plus `--show-superproject-working-tree` to distinguish main worktree, linked worktree, and submodule.
- **Conditional guard (`evaluate_worktree_guard`):**
  - Inside a linked worktree or on a non-protected branch (not `main`/`master`): pass (`0`).
  - On `main`/`master` in the main worktree: pass (`0`) for solo edits with `<= 2` dirty/untracked files, `--parallel` false, and `< 2` concurrent active (`READY`/`IN_PROGRESS`) work items.
  - Block (`1`, rule `worktree-main-blocked`) on `main`/`master` in the main worktree when `--parallel` is true, dirty/untracked files `> 2`, or `>= 2` concurrent active work items exist.
  - Inside a submodule on detached HEAD or protected branch when `--parallel` is true: emit `worktree-submodule-guard` (`1`).
- **Classification (`list_worktrees`):**
  - Parse `git worktree list --porcelain` (strict UTF-8, no `shell=True`).
  - Classify each worktree as `main` (first entry / `git_dir == git_common_dir`), `harness-owned` (path under `.claude/worktrees/`, `.codex/worktrees/`, or `.gemini/antigravity-cli/worktrees/`), `wip` (dirty or unmerged vs base, including detached unmerged or unknown merge state), or `scratch` (clean and verified merged into base).
  - Never emit destructive cleanup instructions for `harness-owned` or `main` worktrees.
- **Cleanup safety (`check_worktree_cleanup`):**
  - Refuse (`1`) removing `main` or `harness-owned` worktrees or dirty `wip` worktrees without explicit warning, and emit `cd <main_root>` before `git worktree remove <path>` guidance when safe.
- **Review package (`build_review_package`):**
  - Verify `git merge-base --is-ancestor <base> HEAD` (invalid/non-ancestor -> `GitError` / `exit 2`).
  - Return deterministic changed file list, commit count, ahead/behind summary, and diff stat for `<base>..HEAD` (no raw secret echoes).

## Invariants & Failure Modes

- Non-git directories, invalid `--review-base` refs, non-ancestor bases, or git command failures MUST fail closed with `GitError` (`exit 2`).
- Windows path comparisons MUST normalize separators and case cleanly before matching `harness-owned` prefixes or `git_dir == git_common_dir`.
- Output never invokes `shell=True` or mutates git state.

## Verification Matrix

| Case | Input / Scenario | Expected Exit | Expected Behavior |
| :--- | :--- | :---: | :--- |
| Good | Solo edit (`<= 2` dirty files) on `main`, or any edit on feature branch / linked worktree | `0` | Passes silently |
| Good | Worktree list containing main, feature `wip`, clean merged `scratch`, and `.codex/worktrees/x` | `0` | Classifies all 4 accurately; protects `harness-owned` |
| Good | Valid ancestor `--review-base` | `0` | Returns deterministic `BASE..HEAD` package |
| Bad | `> 2` dirty files or `--parallel` directly on `main`/`master` | `1` | Fails with `worktree-main-blocked` |
| Bad | Cleanup check targeting `harness-owned` or dirty `wip` worktree | `1` | Refuses removal with clear reason |
| Error | Non-git directory, invalid `--review-base`, or non-ancestor base ref | `2` | Fails closed with `GitError` |

## Acceptance Criteria

- [x] `src/vibe/core/worktree.py` implements canonical detection, conditional guard, porcelain classification, safe cleanup check, and `BASE..HEAD` review package builder using stdlib + existing `vibe.core` helpers only.
- [x] Unit tests in `tests/unit/test_worktree.py` verify real linked worktrees, solo vs parallel/large edits on `main`/`master`, `harness-owned` protection (including Windows case/separators), review package, and non-git / invalid-base `exit 2` errors.
