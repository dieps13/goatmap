# Show Me The Goat Framework Terminology

Shared vocabulary for humans and agents working in this repository. Pair with `AGENTS.md`, `LAWS.md`, and `TRAIL.md`.

## 1. Governance and Planning Artifacts

| Term | Location | Mutable | Purpose |
| :--- | :--- | :--- | :--- |
| **Router** | `AGENTS.md` | Yes | Short session-start index (`<= 80` lines, `< 20 KB`) linking only to `LAWS.md`, `TRAIL.md`, and `LEGEND.md`. |
| **Rules** | `LAWS.md` | Rare | Hard invariants, safety laws, budgets, and anti-rationalization rules (`<= 100` lines). |
| **Process** | `TRAIL.md` | Rare | 2-Gate Batch Autonomy, work sizing, quality loops, and closing steps (`<= 120` lines). |
| **Craft (`craft/`)** | `goat/craft/*.md` | Rare | On-demand topic playbooks (`commit`, `decisions`, `release`, `swarm`, `testing`, `text-style`) with zero outbound links. |
| **RFC** | `goat/map/rfcs/{threads,open,promoted,rejected}/` | Move-only | Unapproved ideas (`open/`), declined ideas (`rejected/`), and opt-in discussions (`threads/`); folder is sole status. Never implement from `threads/` or `open/`. |
| **ADR** | `goat/map/adrs/YYYY-MM-DD-<slug>.md` | Append-only | Decision, rationale, and consequences (`## Decision`; alternatives optional). Supersede with a new dated ADR. |
| **Release Spec** | `goat/map/specs/releases/vX-Y.md` | Progress | Release scope, feature-spec links, and acceptance summary. |
| **Feature Spec** | `goat/map/specs/features/<area>/<name>.md` | Contract | Normative contract containing `## Acceptance Criteria`. |
| **Custom Check** | `goat/gear/*.py` | Yes | Repo-specific Python check executed by `gear-checks` during full `baa check`. |
| **Work Item** | `goat/tracks/{build,debug}/<id>/` | Append-only | Immutable `plan.md`/`issue.md` plus appended `runs/` or `steps/`. State is derived, never hand-written. |
| **Temp Dir** | `goat/camp/{logs,cache}/` | CLI-only | Ephemeral gitignored runtime storage restricted strictly to `logs/*.log` and `cache/*.json`. |

## 2. Five-Layer Markdown DAG

One-way link order enforced by `markdown-dag`:

- Layer 0: `README.md` -> `AGENTS.md` (and non-`goat/` docs).
- Layer 1: `AGENTS.md` -> `LAWS.md`, `TRAIL.md`, `LEGEND.md`.
- Layer 2: `TRAIL.md` -> `LAWS.md`, `LEGEND.md`, `craft/`; `LAWS.md` -> `LEGEND.md`, `craft/`.
- Layer 3: `specs/releases/` -> `specs/features/`, `adrs/`; `specs/features/` -> `specs/features/`, `adrs/`, `craft/`; `adrs/` -> older/acyclic `adrs/`, `rfcs/promoted/`; `tracks/` -> `specs/`, `adrs/`, `craft/`.
- Leaves (zero outbound links): `LEGEND.md`, `craft/`, `rfcs/promoted/`, `rfcs/rejected/`, and quarantined `rfcs/threads/` & `rfcs/open/` (canonical links forbidden).

## 3. Core Checks and Exit Codes

| Check ID | Stage | Purpose |
| :--- | :--- | :--- |
| `markdown-dag` | Fast & Full | Link/anchor resolution, 5-layer DAG, 0-cycle DFS, budgets, and doc hygiene. |
| `camp-guard` | Fast & Full | Enforces `goat/camp/{logs/*.log,cache/*.json}` whitelist and TTL pruning. |
| `safety` | Fast & Full | Scans staged/repo files for secrets and unsafe patterns without echoing values. |
| `protected-files` | Fast & Full | Blocks changes matching `[protected].files` unless `--allow-protected` is authorized. |
| `tracks-health` | Fast & Full | Fails on `STALE` or `ERROR` items in `goat/tracks/`. |
| `branch-guard` | Fast & Full | Enforces opt-in `[git].protect_branches` (and optional `protect_after_tag`). |
| `gear-checks` | Full only | Runs executable Python checks under `goat/gear/*.py`. |

Exit codes: `0` pass, `1` blocking violation, `2` config, tool, safety, or invocation error.

## 4. Derived Work States

`baa status` computes work state from files and git:

- Build: `READY`, `BLOCKED`, `IN_PROGRESS`, `STALE`, `DONE`, `ERROR`.
- Debug: `OPEN`, `INVESTIGATING`, `DONE`, `ERROR`.

## 5. Autonomy and Execution Terms

- **2-Gate Batch Autonomy:** Gate 1 approves the batch plan; waves run autonomously until green or blocked; Gate 2 approves final delivery and commits.
- **Disjoint Wave:** Parallel execution where each worker owns non-overlapping file paths.
- **Two-Stage Review:** Spec compliance check first, then code quality, security, and outside-diff caller review.
- **3-Fix Breaker:** Stop patching after 3 failed attempts on the same failure and re-examine architecture.
- **Protected File:** File glob in `[protected].files` (`goat/config.toml`, `LAWS.md`, `.githooks/*`, `tach.toml`, `pyproject.toml`).
- **Local Mode (`--local`):** Scaffolds inside `goat/` only and adds `goat/` to git `info/exclude`.
