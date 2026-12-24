# RFC: Control Modes and Pluggable Agent Reviewers

- **Date:** 2026-12-24
- **TL;DR:** Add orthogonal `mode` (`cruise`, `guided`, `strict`) and `reviewer` (`human`, `agent`, `both`) settings in `vibe/config.toml` so builders can dial human oversight up or down on any domain profile.

## Problem / Trigger

Users of coding agents have very different risk tolerances and working styles:

- **Outcome-first vibe coders** want to give high-level instructions, receive a working app or result, and review what is missing -- frequent RFC/ADR/plan approval pauses feel like friction.
- **Disciplined engineers** want strict guardrails, protected governance files, and thorough human review, or want to delegate PR/technical verification to a dedicated independent agent loaded with verification skills.

Coupling oversight level to project domain forces every user into the single 2-Gate workflow.

## Proposed Architecture & Options

- **Option A (Recommended) -- Orthogonal `mode` and `reviewer` axes in `vibe/config.toml`:**
  - Configure two independent fields alongside `profile`:
    - `mode = "cruise" | "guided" | "strict"` (default: `guided`).
    - `reviewer = "human" | "agent" | "both"` (default: `both` for `guided`/`strict`, `agent` for `cruise`).
  - Expose optional `vibe init --mode <mode> --reviewer <reviewer>` flags without adding new CLI commands.
  - Behavioral contract per `mode`:
    - **`cruise`:** zero mid-flight approval gates; agent chooses architecture, builds, verifies, and presents a working result plus remaining gaps. Retains a non-negotiable safety floor (`safety`, `tmp-guard`, no destructive git operations, no faked green results).
    - **`guided`:** 2-Gate Batch Autonomy (Gate 1 upfront batch alignment -> autonomous multi-agent execution through green -> Gate 2 final review and commit approval).
    - **`strict`:** tight locks on specs/ADRs/`plan.md`, expanded `[protected].files` (including `vibe/PROCESS.md` and approved specs), and explicit verification evidence before closing.
  - Behavioral contract per `reviewer`:
    - **`human`:** human reviews outputs directly.
    - **`agent`:** an independent verifier agent with fresh context (and optional verification skills) reviews and requests fixes before handing off.
    - **`both`:** verifier agent performs technical/safety/edge-case review first; human approves direction, product fit, or research conclusions.
  - Compose `RULES.md` and `PROCESS.md` from short policy snippets per `mode`/`reviewer` rather than duplicating full 3x3 template matrices.
  - Pros: lets users adjust trust level in one line of `vibe/config.toml` without changing repo structure. Cons: template composition must keep router/core budgets intact and avoid contradictory rules.
- **Option B -- Single fixed 2-Gate workflow with manual prose edits:**
  - Users manually rewrite `vibe/RULES.md` and `vibe/PROCESS.md` per repository.
  - Pros: zero CLI/config changes. Cons: forces every vibe-coder and strict team to hand-edit governance docs and lose reusable defaults.

## Open Questions for Design Alignment

- In `cruise` mode, should `git commit` remain human-approved by default, or offer an opt-in local-branch `auto_commit` setting?
- Should `vibe check` enforce anything mechanically per `mode` (for example, `strict` adding `vibe/PROCESS.md` to `[protected].files`), or should most mode differences live in `PROCESS.md` and `RULES.md`?
- What minimum evidence contract should `reviewer = "agent"` require so an independent verifier agent cannot rubber-stamp unverified output?

## Promotion Criteria

- Maintainer confirms default behaviors for `cruise`, `guided`, and `strict`, resolves the `cruise` commit-approval policy, and promotes the decision into a dated ADR under `vibe/docs/adrs/` and updated specs before coding.
