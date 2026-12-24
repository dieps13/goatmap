# RFC: Optional Swarm & Conditional Worktree Rules in vibe init Templates

- **Date:** 2026-12-21
- **TL;DR:** Decide whether and how `vibe init` templates (`AGENTS.md.tmpl` or `--with-docs`) should ship concise conditional `git worktree` and parallel-agent rules to target repositories.

## Problem / Trigger

`docs/rules/swarm.md` currently exists only inside Vibe's own repository, while `src/vibe/assets/templates/AGENTS.md.tmpl` and `--with-docs` give target repositories no guidance on isolating parallel or high-conflict agent edits into worktrees. (Mechanical enforcement is tracked separately in `2026-12-16-conditional-worktree-guard.md`.)

## Options & Trade-offs

- **Option A -- Add a 1-2 line conditional worktree pointer in `AGENTS.md.tmpl` and optional `docs/rules/swarm.md` under `--with-docs`:** Keeps default `vibe init` minimal and within the `<= 200`-line router budget while giving `--with-docs` users reusable swarm/worktree rules.
- **Option B -- Keep swarm/worktree templates out of `vibe init` entirely:** Zero extra template bytes for solo single-agent users, but multi-agent adopters must author their own worktree rules from scratch.

Preference: **Option A**.

## Promotion Criteria

- Dogfood multi-agent/worktree execution on an external repository initialized with `vibe init`.
- Confirm template wording stays concise (`AGENTS.md` `<= 200` lines) and tool-agnostic; move this RFC to `docs/rfcs/promoted/` and update `cli-contract.md` + `vibe.assets` tests.
