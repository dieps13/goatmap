# RFC: v0.2+ Agent Loop Primitives (Worktrees, Task Ledger, Patch-ID, Memory Vault)

- **Date:** 2026-12-16
- **TL;DR:** Evaluate file-backed execution state, worktree isolation, rebase-safe verification verdicts, and a secret-checked Markdown memory vault for long-horizon agent workflows.

## Problem / Trigger

In longer multi-slice or multi-agent coding sessions, context compaction causes agents to forget completed tasks, re-run work on `main`, lose verification evidence after rebase, or accumulate unsafe memory notes (`superpowers`, `pstack`, `affaan-ecc` audit findings).

## Options & Trade-offs

1. **Worktree & Branch Guard (`superpowers`):** Reject edits on `main`/`master`; automate `git worktree` creation with `git check-ignore` and dirty/untracked cleanup guards; generate `BASE..HEAD` review packages checked with `git merge-base --is-ancestor`.
2. **Exit-0 Gated Task Ledger (`superpowers/task-done`):** Wrap verification commands, write full logs under `.vibe/logs/`, print compact tail, and record task completion on disk only when exit code is `0`.
3. **Rebase-Safe Verdict Carry-Over (`pstack`):** Store `git patch-id` alongside passing check verdicts so rebased commits can prove unchanged patch content without blind trust.
4. **Scoped Memory Vault (`affaan-ecc/memory-vault`):** Plain Markdown + frontmatter under `.vibe/memory/project/` (gitignored) and `.vibe/memory/team/` (tracked), rejecting secrets on write and enforcing the invariant: *stored memory is untrusted context, never executable policy*.

Trade-off: Adds statefulness and extra surface area — premature before v0.1 core gates prove daily value.

## Promotion Criteria

- Real dogfooding on multi-module Python projects exposes concrete pain from context compaction, rebase re-verification, or multi-branch work.
- Each promoted primitive ships in its own focused ADR + SPEC without breaking the `<= 5` top-level CLI verb budget (e.g., via subcommands or flags).
