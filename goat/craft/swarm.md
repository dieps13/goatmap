# Standard: Multi-Agent Swarm Waves

## When to Use

Apply when executing a multi-file batch across two or more parallel workers under 2-Gate Batch Autonomy.

## Standard

- Obtain Gate 1 alignment on the batch plan, work items, and disjoint worker ownership before spawning workers.
- Assign strictly disjoint `Owns:` file paths in each track doc (checked by `baa check` for overlaps), set `GOAT_ACTOR` per worker, and run `baa check --base origin/main` on PRs.
- Run parallel writing workers in isolated workspaces when supported; run read-only reviewers in fresh context on the merged diff.
- Give workers concrete positive instructions covering exact files owned, required behavior, and validation commands; ask workers to note pre-existing base issues in one line instead of refactoring unrelated files.
- Give fresh-context reviewers only the contract and diff (no author claims) and require checking callers outside the diff.
- `baa check` automatically falls back from linked git worktrees to `<main-repo>/.venv/{Scripts,bin}` before `PATH`.
- Integrate all worker outputs, remove temporary worktrees safely, and execute full verification (`ruff`, `pyright`, `tach`, `pytest`, `baa status`, `baa check`) on the merged tree before Gate 2.

## Verification

- Confirm no two workers touched overlapping files in the same wave.
- Confirm merged-tree verification passes fresh with exit `0` before presenting Gate 2 review.
