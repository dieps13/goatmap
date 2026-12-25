# GoatMap Framework Terminology

Shared vocabulary for humans and agents working in this repository. Pair with `AGENTS.md`, `LAWS.md`, and `TRAIL.md`.

## 1. Governance and Planning Artifacts

| Term | Location | Mutable | Purpose |
| :--- | :--- | :--- | :--- |
| **Router** | `AGENTS.md` | Yes | Short session-start index (`<= 80` lines, `< 20 KB`) linking only to `LAWS.md`, `TRAIL.md`, and `LEGEND.md`. |
| **Rules** | `LAWS.md` | Rare | Hard invariants, safety laws, budgets, and anti-rationalization rules (`<= 100` lines; inside `goat/` for `--local`). |
| **Process** | `TRAIL.md` | Rare | 2-Gate Batch Autonomy, work sizing, quality loops, and closing steps (`<= 120` lines; inside `goat/` for `--local`). |
| **Standard (`stds`)** | `goat/map/stds/*.md` | Rare | On-demand topic rules (`commit`, `decisions`, `swarm`, `testing`, `text-style`) with zero outbound links. |
| **RFC** | `goat/map/rfcs/{open,promoted,rejected}/` | Move-only | Non-normative idea proposal; folder name is the sole status. Never implement from `open/`. |
| **ADR** | `goat/map/adrs/YYYY-MM-DD-<slug>.md` | Append-only | Architectural decision record containing `## Decision`. Supersede with a new dated ADR. |
| **Release Spec** | `goat/map/specs/releases/vX-Y.md` | Progress | Release scope, feature-spec links, and acceptance summary. |
| **Feature Spec** | `goat/map/specs/features/<area>/<name>.md` | Contract | Normative contract containing `## Acceptance Criteria`. |
| **Custom Check** | `goat/gear/*.py` | Yes | Repo-specific Python check executed by `gear-checks` during full `gmap check`. |
| **Work Item** | `goat/tracks/{build,debug}/<id>/` | Append-only | Immutable `plan.md`/`issue.md` plus appended `runs/` or `notes/`. State is derived, never hand-written. |
| **Temp Dir** | `goat/camp/{logs,cache}/` | CLI-only | Ephemeral gitignored runtime storage restricted strictly to `logs/*.log` and `cache/*.json`. |

## 2. Five-Layer Markdown DAG

One-way link order enforced by `markdown-dag`:

- Layer 0: `README.md` -> `AGENTS.md` (and non-`goat/` docs).
- Layer 1: `AGENTS.md` -> `LAWS.md`, `TRAIL.md`, `LEGEND.md`.
- Layer 2: `TRAIL.md` -> `LAWS.md`, `LEGEND.md`, `stds/`; `LAWS.md` -> `LEGEND.md`, `stds/`.
- Layer 3: `specs/releases/` -> `specs/features/`, `adrs/`; `specs/features/` -> `specs/features/`, `adrs/`, `stds/`; `adrs/` -> older/acyclic `adrs/`, `rfcs/promoted/`; `tracks/` -> `specs/`, `adrs/`, `stds/`.
- Leaves (zero outbound links): `LEGEND.md`, `stds/`, `rfcs/promoted/`, `rfcs/rejected/`, and quarantined `rfcs/open/` (canonical links forbidden).

## 3. Core Checks and Exit Codes

| Check ID | Stage | Purpose |
| :--- | :--- | :--- |
| `markdown-dag` | Fast & Full | Link/anchor resolution, 5-layer DAG, 0-cycle DFS, budgets, and doc hygiene. |
| `camp-guard` | Fast & Full | Enforces `goat/camp/{logs/*.log,cache/*.json}` whitelist and TTL pruning. |
| `safety` | Fast & Full | Scans staged/repo files for secrets and unsafe patterns without echoing values. |
| `protected-files` | Fast & Full | Blocks changes matching `[protected].files` unless `--allow-protected` is authorized. |
| `gear-checks` | Full only | Runs executable Python checks under `goat/gear/*.py`. |

Exit codes: `0` pass, `1` blocking violation, `2` config, tool, safety, or invocation error.

## 4. Derived Work States

`gmap status` computes work state from files and git:

- Build: `READY`, `BLOCKED`, `IN_PROGRESS`, `STALE`, `DONE`, `ERROR`.
- Debug: `OPEN`, `INVESTIGATING`, `DONE`, `ERROR`.

## 5. Autonomy and Execution Terms

- **2-Gate Batch Autonomy:** Gate 1 approves the batch plan; waves run autonomously until green or blocked; Gate 2 approves final delivery and commits.
- **Disjoint Wave:** Parallel execution where each worker owns non-overlapping file paths.
- **Two-Stage Review:** Spec compliance check first, then code quality, security, and outside-diff caller review.
- **3-Fix Breaker:** Stop patching after 3 failed attempts on the same failure and re-examine architecture.
- **Protected File:** File glob in `[protected].files` (`goat/config.toml`, `LAWS.md`, `.githooks/*`, `tach.toml`, `pyproject.toml`).
- **Local Mode (`--local`):** Scaffolds inside `goat/` only (including `goat/{LAWS,TRAIL,LEGEND}.md`) and adds `goat/` to git `info/exclude`.
