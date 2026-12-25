# ADR: v0.3 Profiles and Control Modes

- **Status:** Accepted
- **Date:** 2026-12-24
- **Supersedes:** [v2 Markdown Context OS and Minimal 3-Command CLI](2026-12-24-v2-markdown-context-os-and-minimal-cli.md) (refines single fixed workflow into composable `prod`/`lab` profiles and `mode`/`reviewer` axes)
- **Promoted-From:** [Two Domain Profiles (prod and lab) and Reference Archives](../rfcs/promoted/2026-12-24-domain-profiles-and-research-refs.md), [Control Modes and Pluggable Agent Reviewers](../rfcs/promoted/2026-12-24-control-modes-and-agent-reviewers.md)

## Context

Vibe v2 established a self-contained `vibe/` Markdown Context OS, a 3-command CLI (`init`, `status`, `check`), 5 core checks, and a single software-delivery workflow (`specs/`, `works/{build,debug}/`, and 2-Gate Batch Autonomy).

Real repositories vary along two independent axes: domain archetype (product shipping vs research/lab discovery) and oversight tolerance (outcome-first vibe coding vs guided batch gates vs strict locks). Coupling both axes to one hardcoded layout forces manual governance rewrites and leaves research teams without PDF-safe citation hygiene.

## Decision

1. **Two domain profiles (`profile = "prod" | "lab"`, default `"prod"`):**
   - Keep the shared backbone identical across profiles: `README.md`, `AGENTS.md`, `vibe/{config.toml,.gitignore,RULES.md,PROCESS.md,TERMS.md}`, `vibe/docs/{stds,adrs,rfcs/{open,promoted,rejected}}/`, `vibe/tools/checks/`, and `vibe/tmp/{logs,cache}/`.
   - `prod` keeps `vibe/docs/specs/{releases,features/core}/` and `vibe/works/{build,debug}/`.
   - `lab` replaces specs/build/debug with `vibe/docs/design/`, `vibe/docs/lit/{surveys,papers}/`, `vibe/refs/{sources.bib,pdfs/}` (`pdfs/` gitignored), and `vibe/works/{survey,lab,deliver}/` (configurable via `[works]`).
   - Reference whitepapers by citekey in inline backticks matching `vibe/refs/sources.bib` and `vibe/refs/pdfs/<citekey>.pdf`. Distill papers once into atomic leaf notes (`vibe/docs/lit/papers/<citekey>.md`, zero outbound links, `<= 80` lines recommended). Exclude `vibe/refs/pdfs/` from `markdown-dag` and full-body `safety` scanning (header prefix check only).
   - Recommend (without enforcing frameworks) separating external `lab` code into `src/<pkg>/`, `labs/` (one-way `labs/ -> src/`), `configs/`, `data/{raw,processed}/`, `artifacts/`, and optional `paper/`. Transitioning a mature `lab` repo to `prod` requires only switching `profile = "prod"` in `vibe/config.toml`.
2. **Orthogonal control axes (`mode` and `reviewer`):**
   - `mode = "cruise" | "guided" | "strict"` (default `"guided"`):
     - `cruise`: zero mid-flight approval gates; retains the non-negotiable safety floor (`safety`, `tmp-guard`, no destructive git ops, no faked green results) and still defaults to human-approved commits (no auto-commit).
     - `guided`: 2-Gate Batch Autonomy (Gate 1 batch alignment -> autonomous parallel waves -> Gate 2 review and commit approval).
     - `strict`: expanded `[protected].files` (including `vibe/PROCESS.md` and approved specs/design) and explicit verification evidence before closing.
   - `reviewer = "human" | "agent" | "both"` (default `"both"` for `guided`/`strict`, `"agent"` for `cruise`):
     - `human`: direct human review.
     - `agent`: independent fresh-context verifier agent reviews contract compliance, diff, callers, and fresh tool output before handoff.
     - `both`: verifier agent runs first; human approves direction, fit, or research conclusions.
3. **Composable template assembly:**
   - Render `RULES.md` and `PROCESS.md` from small composable `mode_*` and `reviewer_*` policy snippets instead of maintaining a duplicated 3x3 template matrix, while keeping core line/byte budgets intact.
4. **Generic `work.py` track engines:**
   - Declare tracks in `[works]` (`plan_tracks`, `log_tracks`, `lab_tracks`).
   - Plan-driven engine (`plan.md` + append-only `runs/*.md`) powers `build`, `deliver`, and `lab`.
   - Lab runs accept `confirmed`, `disproved`, or `inconclusive` outcomes; both `confirmed` and `disproved` close as `DONE` when backed by recorded evidence/commit so verified dead ends are preserved.
   - Log-driven engine (`issue.md` or `topic.md` + append-only `notes/*.md`) powers `debug` (`repro`, `hypothesis`, `fix`, `verified`, `wontfix`) and `survey` (`search`, `screen`, `extract`, `complete`).
5. **Minimal CLI and config compatibility:**
   - Keep exactly 3 CLI subcommands (`init`, `status`, `check`) at version `0.3.0`, adding `--profile`, `--mode`, and `--reviewer` to `vibe init`.
   - Keep config schema `version = 2` with additive `profile`, `mode`, `reviewer`, and optional `[works]` keys.
   - Keep zero runtime dependencies (`dependencies = []`) and the existing 4 one-way `tach.toml` packages.

## Consequences

- `vibe init` supports both software delivery and research/R&D repositories out of the box with zero extra CLI verbs.
- Profile-driven `markdown-dag` enforces `DESIGN`, `LIT_SURVEY`, and `LIT_PAPER` layers in `lab` mode and blocks direct relative links into `vibe/refs/pdfs/` (`dag-refs-pdf-link`).
- `vibe/refs/pdfs/` stays out of Git history while `vibe/refs/sources.bib` remains the single citation registry.
- Existing `prod` repositories stay valid by defaulting `profile = "prod"`, `mode = "guided"`, and `reviewer = "both"`.
