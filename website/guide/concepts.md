# Core Concepts

Vibe (`0.3.1`) pairs a **2-Axis Composable Markdown Context OS** under `vibe/` with a minimal **3-command enforcer CLI** (`init`, `status`, `check`).

## Design Principles

- **Zero runtime dependencies:** Core uses Python `>= 3.11` standard library only.
- **Minimal CLI surface:** Exactly 3 commands: `init`, `status`, and `check`.
- **Two orthogonal axes:** Pick domain structure (`profile`) independently from oversight level (`mode` and `reviewer`).
- **Strict exit codes:** `0` pass, `1` blocking violation, `2` tool, config, safety, or invocation error.

## The 2-Axis Composable Model

### Axis 1: Domain Profiles (`prod` vs `lab`)

- **`prod` (default):** Software delivery with `vibe/docs/specs/{releases,features}/` and `vibe/works/{build,debug}/`.
- **`lab`:** Academic research and applied R&D with:
  - `vibe/docs/briefs/` for research briefs (single `<slug>.md`, modular files such as `problem-statement.md`, `research-questions.md`, `hypotheses.md`, and `methodology.md`, or per-study subfolders `vibe/docs/briefs/<study>/`).
  - `vibe/refs/surveys/` for synthesis matrices comparing papers.
  - `vibe/refs/papers/` for atomic leaf notes (`<citekey>.md`, zero outbound links, `<= 80` lines recommended).
  - `vibe/refs/sources.bib` (tracked single-source BibTeX registry) and `vibe/refs/pdfs/<citekey>.pdf` (gitignored full-text PDFs).
  - `vibe/works/{survey,lab,deliver}/` for literature screening, hypothesis experiments, and outputs.

Recommended external `lab` layout (non-invasive, no ML framework forced):

- `src/<pkg>/`: clean reusable core protected by fast smoke tests in `tests/`.
- `scripts/`: runnable Python pipelines and experiment drivers (one-way `scripts/ -> src/`).
- `notebooks/`: interactive `.ipynb` exploration and plotting (strip outputs before commit; one-way `notebooks/ -> src/`).
- `configs/`: experiment configs with no hardcoded parameters.
- `data/{raw,processed}/`: immutable read-only `raw/` (heavy data gitignored plus tracked `data/manifest.json` checksums).
- `artifacts/`: gitignored model weights and generated outputs.
- `paper/` (optional): manuscript, figures, and tables for academic repos.

When a `lab` repo matures into stable shipping software, switch `profile = "prod"` in `vibe/config.toml` because `RULES.md`, `adrs/`, `rfcs/`, and `stds/` share the same backbone.

### Axis 2: Control Policy (`mode` + `reviewer`)

| Setting | Value | Behavior |
| :--- | :--- | :--- |
| `mode` | `cruise` | Zero mid-flight approval gates. Keeps the non-negotiable safety floor (`safety`, `tmp-guard`, no destructive git ops, no faked green results) and defaults to human-approved commits (no auto-commit). |
| `mode` | `guided` (default) | 2-Gate Batch Autonomy: Gate 1 upfront batch alignment, autonomous parallel waves through green checks, Gate 2 final review and commit approval. |
| `mode` | `strict` | Tight governance locks, expanded `[protected].files` (including `vibe/PROCESS.md` and approved specs/briefs), and explicit verification evidence before closeout. |
| `reviewer` | `human` | Human reviews outputs directly. |
| `reviewer` | `agent` (default in `cruise`) | Independent fresh-context verifier agent inspects contract, diff, callers, and fresh tool output before handoff. |
| `reviewer` | `both` (default in `guided`/`strict`) | Verifier agent runs technical/safety review first; human approves direction, product fit, or research conclusions. |

`vibe init` composes `vibe/RULES.md` and `vibe/PROCESS.md` from reusable `mode_*` and `reviewer_*` policy snippets instead of maintaining a duplicated 3x3 matrix.

## The 5 Core Markdown Files

Keep these entry files concise so agents stay grounded inside fixed line and byte budgets:

| File | Default Budget | Role |
| :--- | :---: | :--- |
| `README.md` | Unbounded | Human entry point: project overview, setup, run, and link to `AGENTS.md` |
| `AGENTS.md` | `80` lines / `20000` bytes | Static agent router wrapped in `<!-- vibe:start -->` / `<!-- vibe:end -->` |
| `vibe/RULES.md` | `100` lines / `20000` bytes | Protected always-on hard laws and composed policy invariants |
| `vibe/PROCESS.md` | `120` lines / `20000` bytes | Human-agent lifecycle, mode gates, and reviewer contract |
| `vibe/TERMS.md` | `100` lines / `20000` bytes | Shared vocabulary (zero-link leaf document) |

Never write active task state into `AGENTS.md`. State is derived from `vibe/works/` and git.

## Profile-Driven One-Way Markdown DAG

`markdown-dag` parses relative `.md` links (ignoring fenced code blocks, HTML comments, and inline code) and enforces a one-way graph with deterministic 3-color DFS cycle detection (`0` cycles allowed).

Shared rules across both profiles:

- `README` -> `AGENTS`, `OTHER`
- `AGENTS` -> `PROCESS`, `RULES`, `TERMS`
- `PROCESS` -> `RULES`, `TERMS`, `STDS`; `RULES` -> `TERMS`, `STDS`
- Leaves (`TERMS`, `STDS`, `RFC_PROMOTED`, `RFC_REJECTED`) -> zero outbound links
- `RFC_OPEN` -> `RFC_OPEN` only (quarantined; zero inbound links from outside)
- `OTHER` -> `OTHER`, `README`, `AGENTS`
- Zero inbound links into `vibe/works/` and zero cross-work-item links

| Profile | Source Category | Allowed Targets |
| :--- | :--- | :--- |
| `prod` | `SPEC_RELEASE` (`vibe/docs/specs/releases/`) | `SPEC_FEATURE`, `ADR` |
| `prod` | `SPEC_FEATURE` (`vibe/docs/specs/features/`) | `SPEC_FEATURE`, `ADR`, `STDS` |
| `prod` | `ADR` (`vibe/docs/adrs/`) | `ADR` (older or same-day acyclic), `RFC_PROMOTED` |
| `prod` | `WORKS` (`vibe/works/`) | `SPEC_RELEASE`, `SPEC_FEATURE`, `ADR`, `STDS`, same work item |
| `lab` | `WORKS` (`vibe/works/`) | `BRIEF`, `ADR`, `REF_SURVEY`, `REF_PAPER`, `STDS`, same work item |
| `lab` | `BRIEF` (`vibe/docs/briefs/`) | `BRIEF`, `ADR`, `REF_SURVEY`, `REF_PAPER`, `STDS` |
| `lab` | `ADR` (`vibe/docs/adrs/`) | `ADR` (older or same-day acyclic), `REF_SURVEY`, `REF_PAPER`, `RFC_PROMOTED` |
| `lab` | `REF_SURVEY` (`vibe/refs/surveys/`) | `REF_SURVEY`, `REF_PAPER` |
| `lab` | `REF_PAPER` (`vibe/refs/papers/`) | None (leaf; cite whitepapers via backtick citekeys) |

In `lab` mode, `vibe/refs/pdfs/` is excluded from `markdown-dag` scanning, and direct relative Markdown links into `vibe/refs/pdfs/` fail with `dag-refs-pdf-link`. Cite papers in backticks matching `vibe/refs/sources.bib`.

## Generic Work Engines & `lab` Outcomes

`vibe/works/` replaces hand-edited status boards with append-only tracks configured under `[works]` (`plan_tracks`, `log_tracks`, `lab_tracks`):

- **Plan-driven tracks (`build`, `deliver`):** `plan.md` + append-only `runs/*.md` (`Plan-SHA`, `Result` in `pass`/`fail`/`partial`, `Actor`, optional `Commit`).
- **Lab track (`lab`):** `plan.md` + append-only `runs/*.md` (`Outcome` in `confirmed`, `disproved`, `inconclusive`). Both `confirmed` and `disproved` close as `DONE` with recorded evidence/commit so verified dead ends are never repeated; `inconclusive` stays active.
- **Log-driven tracks (`debug`, `survey`):**
  - `debug`: `issue.md` + append-only `notes/*.md` (`Type` in `repro`, `hypothesis`, `fix`, `verified`, `wontfix`).
  - `survey`: `topic.md` + append-only `notes/*.md` (`Type` in `search`, `screen`, `extract`, `complete`).

Never write a `Status:` header inside `plan.md`, `issue.md`, or `topic.md`. `vibe status` derives states (`READY`, `BLOCKED`, `IN_PROGRESS`, `STALE`, `OPEN`, `INVESTIGATING`, `DONE`, `ERROR`) and hides `DONE` items unless `--all` is passed.

## Whitelisted `vibe/tmp/` Safety

`vibe/tmp/` is gitignored and strictly CLI-owned. `tmp-guard` enforces the exact whitelist `vibe/tmp/logs/*.log` and `vibe/tmp/cache/*.json`. Foreign files, unexpected directories, or hardlinks trigger `tmp-foreign-file` (exit `1`). During `vibe check`, expired entries older than `[tmp].ttl_days` (default `7`; `0` disables pruning) are removed safely. `vibe status` never prunes.

## Next Steps

- Look up every command and flag in the [CLI Reference](../reference/cli.md).
- Inspect the `vibe/config.toml` schema and 5 core checks in [Config & Checks](../reference/gates.md).
- Copy tool and `lab` configurations from [Languages & Custom Checks](../recipes/index.md).
