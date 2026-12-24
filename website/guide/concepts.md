# Core Concepts

Vibe v2 (`0.2.0`) pairs a structured **Markdown Context OS** under `vibe/` with a minimal **3-command enforcer CLI** (`init`, `status`, `check`).

## Design Principles

- **Zero runtime dependencies:** Core uses Python `>= 3.11` standard library only.
- **Minimal CLI surface:** Exactly 3 commands: `init`, `status`, and `check`.
- **Language-agnostic verification:** Declare native project tools under `[commands]` in `vibe/config.toml`; Vibe ships no language plugins.
- **Strict exit codes:** `0` pass, `1` blocking violation, `2` tool, config, safety, or invocation error.

## The 5 Core Markdown Files

Keep these entry files concise so agents stay grounded inside fixed line and byte budgets:

| File | Default Budget | Role |
| :--- | :---: | :--- |
| `README.md` | Unbounded | Human entry point: project overview, setup, run, and link to `AGENTS.md` |
| `AGENTS.md` | `80` lines / `20000` bytes | Static agent router wrapped in `<!-- vibe:start -->` / `<!-- vibe:end -->` |
| `vibe/RULES.md` | `100` lines / `20000` bytes | Protected always-on hard laws and invariants |
| `vibe/PROCESS.md` | `120` lines / `20000` bytes | Human-agent lifecycle, batch gates, and quality loops |
| `vibe/TERMS.md` | `100` lines / `20000` bytes | Shared vocabulary (zero-link leaf document) |

Never write active task state into `AGENTS.md`. State is derived from `vibe/works/` and git.

## Documentation Folders (`vibe/docs/`)

- `vibe/docs/stds/`: On-demand topic playbooks (commit, decisions, swarm, testing). Zero-link leaf docs.
- `vibe/docs/specs/`: Normative contracts under `releases/` (milestone scope) and `features/` (behavior requiring `## Acceptance Criteria`).
- `vibe/docs/adrs/`: Append-only architecture decision records (`YYYY-MM-DD-<slug>.md`, requiring `## Decision`).
- `vibe/docs/rfcs/{open,promoted,rejected}/`: Non-normative proposals where folder location is status. Files must never contain `- **Status:**`.

## 5-Layer One-Way Markdown DAG

The `markdown-dag` check parses relative `.md` links (ignoring fenced code blocks, HTML comments, and inline code) and enforces a one-way dependency graph with deterministic 3-color DFS cycle detection (`0` cycles allowed).

```text
Layer 0 (Entry):      README.md -> AGENTS.md | OTHER
Layer 1 (Governance): AGENTS.md -> RULES.md | PROCESS.md | TERMS.md
                      PROCESS.md -> RULES.md | TERMS.md | stds/
                      RULES.md -> TERMS.md | stds/
Layer 2 (Contracts):  specs/releases/ -> specs/features/ | adrs/
                      specs/features/ -> specs/features/ | adrs/ | stds/
Layer 3 (Decisions):  adrs/ -> adrs/ (older or same-day acyclic) | rfcs/promoted/
Layer 4 (Leaves):     TERMS.md, stds/, rfcs/promoted/, rfcs/rejected/ -> (no outbound links)

Quarantined / Sidecar:
  rfcs/open/ -> rfcs/open/ only (no inbound links from outside)
  works/     -> specs/releases/ | specs/features/ | adrs/ | stds/ | same work item only
                (no inbound links from outside vibe/works/; no cross-work-item links)
  OTHER      -> OTHER | README.md | AGENTS.md (e.g., website/ docs)
```

| Source Category | Allowed Targets |
| :--- | :--- |
| `README` (`README.md`) | `AGENTS`, `OTHER` |
| `AGENTS` (`AGENTS.md`) | `PROCESS`, `RULES`, `TERMS` |
| `PROCESS` (`vibe/PROCESS.md`) | `RULES`, `TERMS`, `STDS` |
| `RULES` (`vibe/RULES.md`) | `TERMS`, `STDS` |
| `TERMS` (`vibe/TERMS.md`) | None (leaf) |
| `STDS` (`vibe/docs/stds/`) | None (leaf) |
| `SPEC_RELEASE` (`vibe/docs/specs/releases/`) | `SPEC_FEATURE`, `ADR` |
| `SPEC_FEATURE` (`vibe/docs/specs/`) | `SPEC_FEATURE`, `ADR`, `STDS` |
| `ADR` (`vibe/docs/adrs/`) | `ADR` (older or same-day acyclic), `RFC_PROMOTED` |
| `RFC_PROMOTED` (`vibe/docs/rfcs/promoted/`) | None (leaf) |
| `RFC_REJECTED` (`vibe/docs/rfcs/rejected/`) | None (leaf) |
| `RFC_OPEN` (`vibe/docs/rfcs/open/`) | `RFC_OPEN` only (quarantined) |
| `WORKS` (`vibe/works/`) | `SPEC_RELEASE`, `SPEC_FEATURE`, `ADR`, `STDS`, same work item |
| `OTHER` (external docs such as `website/`) | `OTHER`, `README`, `AGENTS` |

Additional DAG invariants:

- **Zero inbound links to `vibe/works/`:** Governance docs, specs, ADRs, and external docs must use inline backticks when referencing `vibe/works/`.
- **Quarantined `rfcs/open/`:** Nothing outside `rfcs/open/` may link into it, and open RFCs may not link to canonical docs.
- **Same-day acyclic ADRs:** ADRs may reference older ADRs or same-day ADRs as long as the link graph stays acyclic under DFS cycle detection.
- **Templates skipped:** Files whose basename starts with `_` (such as `_template.md`) bypass link and DAG validation.
- **Relative links only:** Use relative `.md` links for intra-repo references so links validate locally and on GitHub.

## Derived Status & Append-Only `vibe/works/`

Shared progress files cause merge conflicts when multiple developers or agents work in parallel. Vibe replaces editable status boards with append-only directories under `vibe/works/`:

- **Build track** (`vibe/works/build/<YYYY-MM-DD>-<slug>/`): contains `plan.md` plus append-only `runs/*.md` summaries referencing `Plan-SHA`, `Result` (`pass`, `fail`, `partial`), `Actor`, and optional `Commit`.
- **Debug track** (`vibe/works/debug/<YYYY-MM-DD>-<slug>/`): contains `issue.md` plus append-only `notes/*.md` entries with `Type` (`repro`, `hypothesis`, `fix`, `verified`, `wontfix`), `Actor`, and optional `Commit`.

Never write a `Status:` header inside `plan.md` or `issue.md`. `vibe status` derives states directly from files and git history:

- **Build states:** `READY`, `BLOCKED` (waiting on `Depends-On`), `IN_PROGRESS`, `STALE` (`Plan-SHA` mismatch), `DONE` (`Result: pass` with commit present in git), `ERROR`.
- **Debug states:** `OPEN`, `INVESTIGATING`, `DONE` (`wontfix` or `verified`), `ERROR`.

By default, `vibe status` hides `DONE` items; pass `vibe status --all` to display completed work.

## 2-Gate Batch Autonomy

Instead of pausing before every tiny slice, Vibe v2 supports high-throughput batch execution with two explicit human checkpoints:

```text
[Gate 1: Batch Alignment] -> Autonomous Parallel Waves -> [Gate 2: Final Review & Commit]
```

1. **Gate 1 (Upfront Batch Alignment):** Human approves the batch scope, target specs/ADRs, file ownership boundaries (`Owns:` per worker), and verification commands once up front.
2. **Autonomous Parallel Waves:** Independent workers execute concurrently in disjoint paths or worktrees, append run/note files under `vibe/works/`, and pass `vibe check --fast` and `vibe check` independently.
3. **Gate 2 (Final Review & Commit Approval):** Agents present consolidated diffs, fresh check outputs with exit codes, skipped items, and remaining risks. Humans approve before any commit or push.

## Whitelisted `vibe/tmp/` Safety

`vibe/tmp/` is gitignored and strictly CLI-owned. The `tmp-guard` check enforces an exact whitelist:

- `vibe/tmp/logs/*.log`
- `vibe/tmp/cache/*.json`

Any other directory, unexpected file extension, root-level file, or hardlink inside `vibe/tmp/` triggers a `tmp-foreign-file` failure (exit `1`) so human notes or important artifacts are never silently deleted. During `vibe check`, expired whitelisted files older than `[tmp].ttl_days` (default `7`; set `0` to disable pruning) are safely removed. `vibe status` inspects `vibe/tmp/` read-only without pruning.

## Next Steps

- Look up every command and flag in the [CLI Reference](../reference/cli.md).
- Inspect the `vibe/config.toml` schema and 5 core checks in [Config & Checks](../reference/gates.md).
- Copy tool configurations from [Languages & Custom Checks](../recipes/index.md).
