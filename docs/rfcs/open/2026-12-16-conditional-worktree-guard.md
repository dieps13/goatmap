# RFC: Conditional Worktree & Branch Guard

- **Date:** 2026-12-16
- **TL;DR:** Enforce isolated `git worktree` usage and block direct edits on `main`/`master` for parallel or high-conflict work while keeping small solo edits low-friction.

## Problem / Trigger

`docs/rules/swarm.md` documents worktree isolation in prose only for Vibe's own repository. In larger multi-agent or risky refactoring sessions, agents still risk editing directly on `main`/`master` or colliding in a shared working tree (`superpowers` audit finding). Cross-slice `Depends-On`/`Owns` DAG inspection is tracked separately in `2026-12-20-plan-dag-coordination.md`.

## Options & Trade-offs

- **Option A -- Conditional guard + optional helper flags:** Keep 1-2 file solo edits fast on the active tree, while refusing direct edits on `main`/`master` when parallel or high-conflict work is declared; provide safe `git worktree` create/cleanup checks (`git check-ignore`, dirty/untracked guard) and `BASE..HEAD` review packages (`git merge-base --is-ancestor`). Balances safety and daily ergonomics.
- **Option B -- Unconditional worktree for every edit:** Strongest isolation, but adds heavy friction and `.venv`/path overhead for trivial 1-2 file fixes.

Preference: **Option A**.

## Promotion Criteria

- Real dogfooding exposes repeated branch/worktree conflicts or accidental direct commits on `main`/`master`.
- Move this RFC to `docs/rfcs/promoted/` and publish an ADR + SPEC keeping top-level CLI verbs at `<= 5` (flags or subcommands rather than verb sprawl).
