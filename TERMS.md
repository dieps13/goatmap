# Vibe Management Framework Terminology

Shared vocabulary for humans, coordinators, workers, and reviewers working in this repository. Pair this file with [AGENTS.md](AGENTS.md) and [RULES.md](RULES.md).

## 1. Governance & Planning Artifacts

Lifecycle flow: `RFC (open) -> RFC (promoted) + ADR -> Release SPEC + Feature SPEC -> Slice Plan (plan.md) -> Run Summary + Evidence -> Commit`.

| Term | Location | Git | Mutable | Purpose |
| :--- | :--- | :--- | :--- | :--- |
| **Router** | [AGENTS.md](AGENTS.md), [RULES.md](RULES.md), [docs/rfcs/README.md](docs/rfcs/README.md) | Tracked | Yes | Short entry docs (`<= 200` lines, `< 20,000` bytes) that route agents to active rules and specs. |
| **RFC** | `docs/rfcs/{open,promoted,rejected}/` | Tracked | Move-only | Non-normative idea proposal; folder name is the sole status. Never implement directly from `open/`. |
| **ADR** | `docs/decisions/YYYY-MM-DD-<slug>.md` | Tracked | Append-only | Architectural decision record; supersede old decisions with a new dated file instead of rewriting history. |
| **Release SPEC** | `docs/specs/releases/vX-Y.md` | Tracked | Progress only | Release scope, feature-spec index, vertical-slice order, and release acceptance criteria. |
| **Feature SPEC** | `docs/specs/features/<area>/<name>.md` | Tracked | Contract | Normative contract (`MUST` / `MUST NOT`), invariants, verification matrix, and acceptance criteria. |
| **Slice Plan** | `.vibe/work/build/<release>/<slice-id>/plan.md` | Ignored | Immutable once locked | Concrete per-slice execution plan (`Depends-On`, `Owns`, files, waves, decisions, checks). Must omit `- **Status:**`. |
| **Run Summary** | `.vibe/work/<track>/.../runs/YYYY-MM-DD_<actor>.md` | Ignored | Append per run | Concise (`<= 50` lines) execution record with header (`Plan`, `Plan-SHA`, `Member`, `Actor`, `Result`, `Commit`, `Checks`, `Evidence`). |
| **Evidence** | `.vibe/work/<track>/.../evidence/<id>.{json,log}` | Ignored | Immutable | Machine-recorded output from `vibe check --record` (`green`, `red`, or `fail`) with SHA-256 log and code-snapshot hashes. |
| **Triage Ledger** | `.vibe/work/debug/<YYYY-MM-DD-slug>/findings.tsv` | Ignored | Append/triage | UTF-8 LF 9-column ledger tracking `HIGH`/`MEDIUM`/`LOW` findings (`open`, `fixed`, `deferred`, `rejected`). |
| **Manifest** | `.vibe/manifest.json` | Tracked | Managed by `vibe init` | SHA-256 ledger detecting drift on Vibe-managed scaffold files (excludes user-owned `vibe.toml`). |
| **Memory Vault** | `.vibe/memory/{project,team}/` | `project` ignored / `team` tracked | Create-only (`supersede`) | Scoped immutable Markdown notes scanned for secrets and hidden Unicode, recalled within token budget and nonce fences (`vibe memory`). |
| **Verdict Cache** | `.vibe/tmp/verdicts/<sha256>.json` | Ignored | Replace on store | Rebase-safe cache of passing stage verdicts keyed by `git patch-id --stable`, stage, base ref, version, and config digest (`vibe check --reuse-verdict`). |
| **Convergence Audit** | `vibe doctor --converge <spec>` | Read-only (opt-in `.vibe/work/` append) | Append-only findings | Deterministic check classifying `missing`, `partial`, `contradicts`, and `unrequested` gaps from files/symbols rather than checkboxes. |
| **CI Security Gate / Anti-Skip Aggregator** | `vibe check --gate ci-security`, `docs/recipes/ci/ci_green.py` | Tracked | Opt-in gate + recipe | Static GitHub Actions workflow security audit plus stdlib `ci-green` job aggregator rejecting skipped, failed, cancelled, missing, or unlisted jobs. |
| **Language Adapter Recipe / Skill Pack** | `docs/recipes/languages/`, `skills/<name>/SKILL.md` | Tracked | Optional docs / packs | Copy-paste `[commands]`/`floor_patterns`/LSP/MCP setup guides and standalone `SKILL.md` packs validated by `vibe check --gate skill-lint`. |

## 2. Work Tracks & Derived States

`vibe doctor --work` inspects local `.vibe/work/` directories across three tracks:

- **Build Track** (`build/<release>/<slice-id>/`): planned feature slices with immutable `plan.md`, `runs/*.md`, and mandatory `Evidence:` on passing coordinator/solo runs.
- **Debug Track** (`debug/<YYYY-MM-DD-slug>/`): standalone bugs and audits driven by `findings.tsv` and `evidence/` (no `plan.md` required).
- **Legacy Track** (`<release>/<work-id>/`, e.g. `v0-1/*`): pre-two-track plans kept backwards compatible with optional `Evidence:`.

Derived work-item states (never hand-written inside `plan.md`):

| State | Meaning |
| :--- | :--- |
| `PENDING` | No run summaries yet (standalone non-DAG plan or `debug/` folder without `findings.tsv`). |
| `BLOCKED` | Unstarted DAG-participating plan waiting for one or more `Depends-On` items to reach `DONE` (introduced in v0.2). |
| `READY` | Unstarted DAG-participating plan whose `Depends-On` items are all `DONE` and ready to execute (introduced in v0.2). |
| `IN_PROGRESS` | Runs exist (or triage issues remain) without a valid committed passing coordinator/solo record. |
| `STALE` | `Plan-SHA` mismatches current `plan.md` bytes or linked `green` evidence `content_sha256` does not match the code snapshot. |
| `DONE` | Valid passing coordinator/solo run backed by an existing git commit (plus valid `green` evidence on `build/`), or fully triaged `debug/` ledger. |

## 3. Execution, Swarm & Enforcement Terms

- **Vertical Slice:** Smallest end-to-end unit delivering verifiable behavior with `good`, `bad`, and `error` tests and reviewed at a Human Review Gate.
- **Lock Plan:** Human approval freezing a slice `plan.md` that already exists on disk before coding begins. Any later edit changes `Plan-SHA` and makes prior runs `STALE`.
- **Swarm / Wave:** Parallel execution of tasks with strictly disjoint file ownership inside isolated worktrees (`workspace:"share"`), coordinated in ordered waves ([docs/rules/swarm.md](docs/rules/swarm.md)).
- **Coordinator / Worker / Reviewer:** Coordinator owns integration, merges, and final verification; Workers implement bounded disjoint file sets; Reviewers run read-only in `workspace:"inherit"` with fresh context.
- **Two-Stage Review:** Spec compliance review first (contract vs diff), then code quality, safety, and boundary review (including callers outside the diff).
- **Human Review Gate:** Mandatory pause after each slice (or promotion batch) for human approval before `git commit` or `git push` ([docs/rules/decisions.md](docs/rules/decisions.md), [docs/rules/commit.md](docs/rules/commit.md)).
- **Core Gate:** Built-in deterministic check (`doc-check`, `safety-scan`, `floor-guard`, `config-protection`, `custom-checks`).
- **External Command:** Language-agnostic repo command declared under `[commands].fast` or `[commands].full` in `vibe.toml`.
- **Custom Check:** Project-specific Python enforcer under `.vibe/checks/*.py` converting recurring review mistakes into permanent checks ([docs/rules/text-style.md](docs/rules/text-style.md)).
- **Protected Config:** Files guarded by `config-protection` (`vibe.toml`, `.githooks/*`, `tach.toml`, `pyproject.toml`); modifying them requires explicit human approval.

## 4. Commonly Confused Pairs

- **SPEC vs Slice Plan:** A **SPEC** (`docs/specs/`) defines *what* the system must guarantee and is tracked in Git. A **Slice Plan** (`.vibe/work/.../plan.md`) defines *how* one slice is built (files, waves, checks) and is gitignored. Never ask the human to "lock a plan" before the actual `plan.md` file exists on disk.
- **Approve SPEC vs Lock Plan:** Approving a Release/Feature SPEC authorizes drafting slice `plan.md` files -- not writing code. Coding starts only after the slice `plan.md` is inspected and locked.
- **`--stage fast` vs `--stage full`:** `fast` runs core gates (except `custom-checks`) plus `[commands].fast` for pre-commit loops; `full` adds `custom-checks` and `[commands].full` for final slice proof.
- **Exit codes:** `0` pass, `1` blocking violation/drift/triage failure, `2` tool, config, safety, or invocation error (never mask `2` as `0`).
