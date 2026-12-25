# Parallel Swarm Standard

## When to Use

Read when two or more agents or contributors edit the repository concurrently.

## Standard

- Issue every worker a concise brief stating `Goal`, strictly disjoint `Owns:` paths, `Read-only:` references, required verify commands, and a short report format.
- Isolate concurrent writers in separate `git worktree` checkouts; two writers editing different lines of the same file is still shared mutation.
- Keep orchestration flat (`depth <= 1`): workers must not spawn sibling workers or sub-reviewers, and coordinators hand off file paths instead of pasting full chat history.
- Forbid workers from editing outside `Owns:`, refactoring unrelated files (log base issues in one line), or running `git commit` or `git push`.
- Dispatch fresh-context reviewers with only `contract + diff + callers outside the diff` (stripping author rationale); require concrete failing cases or valid zero-finding verdicts.
- Have the coordinator integrate waves, remove temporary worktrees safely, and run full verification on the merged tree before Gate 2.

## Verification

Confirm zero overlapping `Owns:` paths in the wave, inspect `git status` and `gmap status`, and run `gmap check` fresh on the merged tree.
