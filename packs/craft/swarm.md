# Parallel Swarm Standard

## When to Use

Read when two or more agents or contributors edit the repository concurrently.

## Standard

- Issue every worker a concise brief stating `Goal`, strictly disjoint `Owns:` paths, `Read-only:` references, required verify commands, and a short report format.
- Declare `Owns:` in each track doc (checked by `baa check` for overlaps), set `GOAT_ACTOR` per worker, and run `baa check --base origin/main` on PRs.
- Isolate concurrent writers in separate `git worktree` checkouts created before spawning workers; two writers editing different lines of the same file is still shared mutation.
- Never run bare `git stash pop`, `drop`, or `clear` (all worktrees share one stash); set work aside with a WIP commit on the task branch.
- Keep orchestration flat (`depth <= 1`): workers must not spawn sibling workers or sub-reviewers, and coordinators hand off file paths instead of pasting full chat history.
- Forbid workers from editing outside `Owns:`, writing outside their worktree via absolute paths, mutating a shared main `.venv`, refactoring unrelated files (log base issues in one line), or running `git commit` or `git push`.
- Dispatch fresh-context reviewers with only `contract + diff + callers outside the diff` (stripping author rationale); require concrete failing cases or valid zero-finding verdicts.
- Have the coordinator freeze shared contracts before issuing waves, serialize heavy host checks (full tests or GPU jobs), integrate waves, remove temporary worktrees safely, run `baa check --record` after rebase/integration (or set `[git].commit_check = "tracked"`), escalate design or protected-file conflicts to the human, and run full verification on the merged tree before Gate 2.

## Verification

Confirm zero overlapping `Owns:` paths in the wave, inspect `git status` and `baa status`, and run `baa check` fresh on the merged tree.
