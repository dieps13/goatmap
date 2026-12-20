# RFC: Swarm Coordination Harness (4-Checkpoint Model)

- **Date:** 2026-12-20
- **TL;DR:** Define how Vibe acts as a deterministic rail-and-inspection harness coordinating native coding-agent swarms across four checkpoints without becoming an LLM orchestrator.

## Problem / Trigger

Multi-agent swarms accelerate implementation by running parallel workers, but without shared mechanical boundaries they introduce merge conflicts, cross-layer dependency drift, silent rule weakening (such as new suppressions or weakened configs), and integration regressions when branches are merged back together.

## Options & Trade-offs

Keep responsibilities strictly separated:

- **Native Agent Swarms** (Claude Code, Antigravity, Codex, Cursor) handle task decomposition, worker messaging, and parallel code generation.
- **Vibe** remains a deterministic, agent-agnostic CLI and Git harness (never an LLM orchestrator) enforcing shared architecture boundaries and inspection checkpoints:
  1. **Checkpoint 1 — Pre-coding shared contracts:** Enforce module isolation via `tach.toml`, decompose work along vertical slice specs, and avoid merge hotspots using local `.vibe/work/<release>/<work-id>/{plan.md, runs/YYYY-MM-DD_<actor>.md}` for execution state and dated paths (`YYYY-MM-DD-<slug>.md`) for tracked ADRs/RFCs with no manual documentation indexes.
  2. **Checkpoint 2 — In-flight workspace isolation:** Run each writing worker in an isolated `git worktree` (or isolated share workspace) using `vibe check -C <worktree> --stage fast --json --non-interactive` so parallel workers never overwrite state or hang on PTY prompts (optionally wrapped by v0.2 `git worktree` helpers).
  3. **Checkpoint 3 — Worker completion gate:** Replace subjective worker self-reports with deterministic `0`/`1`/`2` JSON verdicts enforcing `tach`, `config-protection`, `floor-guard`, `safety-scan`, and `doc-check` (and a v0.2 exit-0 gated `task-done` ledger).
  4. **Checkpoint 4 — Post-merge integration gate:** Coordinator runs `vibe check --stage full --base main --json` after merging worker branches to catch cross-module regressions (with optional v0.2 `git patch-id` verdict reuse across clean rebases).

- **Plan-vs-Run Status CLI (`vibe doctor --work`):** Implemented in v0.1 without adding a top-level command. `plan.md` is immutable and MUST omit `- **Status:**` (single source of truth). `vibe doctor --work` inspects `.vibe/work/<release>/<work-id>/{plan.md, runs/YYYY-MM-DD_<actor>[_<seq>].md}` via the 7-line header (`Plan`, `Plan-SHA`, `Member`, `Actor`, `Result`, `Commit`, `Checks`) and `sha256_file(plan.md)[:8]` to derive `PENDING`, `IN_PROGRESS`, `STALE`, or `DONE` (`DONE` only when `coordinator` or `solo` reports `Result: pass`, `Plan-SHA` matches `plan.md`, and `Commit` exists via `git cat-file -e`).
- **File-Based Multi-Slice DAG Coordination (v0.1.1 / v0.2 Candidate):** Extend immutable `plan.md` headers with two optional static fields -- `Depends-On` (upstream `work-id` list that must reach `DONE`) and `Owns` (disjoint file/glob list the work unit may edit) -- without introducing a `Status:` field or LLM orchestrator. `vibe doctor --work` then splits `PENDING` into `BLOCKED` (upstream incomplete; agents wait) vs `READY` (all upstream `DONE`; safe to run in parallel), fails closed on dependency cycles (`exit 2`) and overlapping `Owns` patterns across concurrent `READY`/`IN_PROGRESS` items (`exit 1`), and can render a fresh Mermaid DAG view directly from `Depends-On` (zero hand-drawn stale diagrams). Splitting specs into file-disjoint leaf work units plus shared-file integration nodes allows independent slices to progress concurrently while native swarm coordinators poll `vibe doctor --work --json` between waves.

Trade-off: Keeping v0.1 core lean and stdlib-only (reusing `-C`, `--json`, `--non-interactive`, and core gates) avoids premature orchestration complexity and defers stateful worktree/ledger automation to v0.2+ until dogfooding proves recurring friction.

## Promotion Criteria

- Successfully dogfood parallel subagent/swarm execution across Slices 2-4 of `vibe` itself using existing v0.1 flags and isolated workspaces / `git worktree`.
- Identify concrete workflow friction that justifies promoting `Depends-On`/`Owns` DAG inspection, `worktree` helpers, `task-done` ledger, or `patch-id` verdict reuse into a formal ADR + SPEC without exceeding the `<= 5` top-level CLI verb budget.
