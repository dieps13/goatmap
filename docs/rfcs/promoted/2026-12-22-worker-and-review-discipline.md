# RFC: Worker Scope Bounding, Unbiased Review, and Positive Instructions

- **Date:** 2026-12-22
- **TL;DR:** Codify three empirical agent-coordination rules in `docs/rules/swarm.md`: bounded worker scope, claim-stripped fresh-context review with outside-diff caller audits, and positive instruction phrasing.

## Problem / Trigger

Multi-agent runs and subagent reviews degrade when workers invent extra gates or refactor unrelated base issues, when reviewers anchor on the author's explanation instead of the contract and callers outside the diff, or when briefs rely on bare prohibitions instead of positive recipes (`agent-skills/skills/doubt-driven-development`, `ponytail/skills/ponytail-review`, `cursor-plugins-pstack/pstack/skills/poteto-mode/worker.md`, `superpowers/docs/superpowers/specs/2026-06-10-positive-instruction-redesign-design.md`).

## Options & Trade-offs

- **Option A -- Add a compact 3-bullet section to `docs/rules/swarm.md`:** Zero CLI/runtime bloat, immediately reusable across subagent and `/swarm` sessions, and stays on-demand outside `AGENTS.md`'s router budget.
- **Option B -- Inline all rules into `AGENTS.md` or enforce via custom scripts:** Bloats session-start tokens (`AGENTS.md` budget) or over-engineers prose review discipline prematurely.

Chosen: **Option A**.

## Promotion Criteria

Adopted directly in [docs/rules/swarm.md](../../rules/swarm.md) (Section 4: Worker & Review Discipline).
