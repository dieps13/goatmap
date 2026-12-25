# Core Concepts

GoatMap (`0.3.1`) pairs a **2-Axis Composable Markdown Context OS** under `goat/` with a minimal **3-command enforcer CLI** (`init`, `status`, `check`).

## Design Principles

- **Zero runtime dependencies:** Core uses Python `>= 3.11` standard library only.
- **Minimal CLI surface:** Exactly 3 commands: `init`, `status`, and `check`.
- **Two orthogonal axes:** Pick domain structure (`profile`) independently from oversight level (`mode` and `reviewer`).
- **Strict exit codes:** `0` pass, `1` blocking violation, `2` tool, config, safety, or invocation error.

## The 2-Axis Composable Model

### Axis 1: Domain Profiles (`prod` vs `lab`)

- **`prod` (default):** Software delivery with `goat/map/specs/{releases,features}/` and `goat/tracks/{build,debug}/`.
- **`lab`:** Academic research and applied R&D with:
  - `goat/map/briefs/` for research briefs (single `<slug>.md`, modular files such as `problem-statement.md`, `research-questions.md`, `hypotheses.md`, and `methodology.md`, or per-study subfolders `goat/map/briefs/<study>/`).
  - `literature/surveys/` for synthesis matrices comparing papers.
  - `literature/findings/` for atomic leaf notes (`<citekey>.md`, zero outbound links, `<= 80` lines recommended).
  - `literature/sources.bib` (tracked single-source BibTeX registry) and `literature/archive/YYYY_FirstAuthor_ShortTitle.pdf` (gitignored full-text PDFs).
  - `goat/tracks/{survey,lab,deliver}/` for literature screening, hypothesis experiments, and outputs.

Recommended external `lab` layout (non-invasive, no ML framework forced):

- `src/<pkg>/`: clean reusable core protected by fast smoke tests in `tests/`.
- `scripts/`: runnable Python pipelines and experiment drivers (one-way `scripts/ -> src/`).
- `notebooks/`: interactive `.ipynb` exploration and plotting (strip outputs before commit; one-way `notebooks/ -> src/`).
- `configs/`: experiment configs with no hardcoded parameters.
- `data/{raw,processed}/`: immutable read-only `raw/` (heavy data gitignored plus tracked `data/manifest.json` checksums).
- `artifacts/`: gitignored model weights and generated outputs.
- `paper/` (optional): manuscript, figures, and tables for academic repos.

When a `lab` repo matures into stable shipping software, switch `profile = "prod"` in `goat/config.toml` because `LAWS.md`, `craft/`, `adrs/`, and `rfcs/` share the same backbone.

### Axis 2: Control Policy (`mode` + `reviewer`)

| Setting | Value | Behavior |
| :--- | :--- | :--- |
| `mode` | `cruise` | Zero mid-flight approval gates. Keeps the non-negotiable safety floor (`safety`, `camp-guard`, no destructive git ops, no faked green results) and defaults to human-approved commits (no auto-commit). |
| `mode` | `guided` (default) | 2-Gate Batch Autonomy: Gate 1 upfront batch alignment, autonomous parallel waves through green checks, Gate 2 final review and commit approval. |
| `mode` | `strict` | Tight governance locks, expanded `[protected].files` (including `TRAIL.md`, or `goat/TRAIL.md` in `--local`, and approved specs/briefs), and explicit verification evidence before closeout. |
| `reviewer` | `human` | Human reviews outputs directly. |
| `reviewer` | `agent` (default in `cruise`) | Independent fresh-context verifier agent inspects contract, diff, callers, and fresh tool output before handoff. |
| `reviewer` | `both` (default in `guided`/`strict`) | Verifier agent runs technical/safety review first; human approves direction, product fit, or research conclusions. |

`gmap init` composes `LAWS.md` and `TRAIL.md` (`goat/LAWS.md` and `goat/TRAIL.md` in `--local`) from reusable `mode_*` and `reviewer_*` policy snippets instead of maintaining a duplicated 3x3 matrix.

## The 5 Core Markdown Files

Keep these entry files concise so agents stay grounded inside fixed line and byte budgets:

| File | Default Budget | Role |
| :--- | :---: | :--- |
| `README.md` | Unbounded | Human entry point: project overview, setup, run, and link to `AGENTS.md` |
| `AGENTS.md` | `80` lines / `20000` bytes | Static agent router wrapped in `<!-- goat:start -->` / `<!-- goat:end -->` |
| `LAWS.md` | `100` lines / `20000` bytes | Protected always-on hard laws and composed policy invariants (inside `goat/` for `--local`) |
| `TRAIL.md` | `120` lines / `20000` bytes | Human-agent lifecycle, mode gates, and reviewer contract (inside `goat/` for `--local`) |
| `LEGEND.md` | `100` lines / `20000` bytes | Shared vocabulary (zero-link leaf document; inside `goat/` for `--local`) |

Never write active task state into `AGENTS.md`. State is derived from `goat/tracks/` and git.

## Profile-Driven One-Way Markdown DAG

`markdown-dag` parses relative `.md` links (ignoring fenced code blocks, HTML comments, and inline code) and enforces a one-way graph with deterministic 3-color DFS cycle detection (`0` cycles allowed).

Shared rules across both profiles:

- `README` -> `AGENTS`, `OTHER`
- `AGENTS` -> `TRAIL`, `LAWS`, `LEGEND`
- `TRAIL` -> `LAWS`, `LEGEND`, `CRAFT`; `LAWS` -> `LEGEND`, `CRAFT`
- Leaves (`LEGEND`, `CRAFT`, `RFC_PROMOTED`, `RFC_REJECTED`) -> zero outbound links
- `RFC_OPEN` -> `RFC_OPEN` only (quarantined; zero inbound links from outside)
- `OTHER` -> `OTHER`, `README`, `AGENTS`
- Zero inbound links into `goat/tracks/` and zero cross-work-item links

| Profile | Source Category | Allowed Targets |
| :--- | :--- | :--- |
| `prod` | `SPEC_RELEASE` (`goat/map/specs/releases/`) | `SPEC_FEATURE`, `ADR` |
| `prod` | `SPEC_FEATURE` (`goat/map/specs/features/`) | `SPEC_FEATURE`, `ADR`, `CRAFT` |
| `prod` | `ADR` (`goat/map/adrs/`) | `ADR` (older or same-day acyclic), `RFC_PROMOTED` |
| `prod` | `TRACKS` (`goat/tracks/`) | `SPEC_RELEASE`, `SPEC_FEATURE`, `ADR`, `CRAFT`, same work item |
| `lab` | `TRACKS` (`goat/tracks/`) | `BRIEF`, `ADR`, `LIT_SURVEY`, `LIT_FINDING`, `CRAFT`, same work item |
| `lab` | `BRIEF` (`goat/map/briefs/`) | `BRIEF`, `ADR`, `LIT_SURVEY`, `LIT_FINDING`, `CRAFT` |
| `lab` | `ADR` (`goat/map/adrs/`) | `ADR` (older or same-day acyclic), `LIT_SURVEY`, `LIT_FINDING`, `RFC_PROMOTED` |
| `lab` | `LIT_SURVEY` (`literature/surveys/`) | `LIT_SURVEY`, `LIT_FINDING` |
| `lab` | `LIT_FINDING` (`literature/findings/`) | None (leaf; cite whitepapers via backtick citekeys) |

In `lab` mode, `literature/archive/` is excluded from `markdown-dag` scanning, and direct relative Markdown links into `literature/archive/` fail with `dag-lit-archive-link`. Cite papers in backticks matching `literature/sources.bib`.

## Generic Work Engines & `lab` Outcomes

`goat/tracks/` replaces hand-edited status boards with append-only tracks configured under `[tracks]` (`plan_tracks`, `log_tracks`, `lab_tracks`):

- **Plan-driven tracks (`build`, `deliver`):** `plan.md` + append-only `runs/*.md` (`Plan-SHA`, `Result` in `pass`/`fail`/`partial`, `Actor`, optional `Commit`).
- **Lab track (`lab`):** `plan.md` + append-only `runs/*.md` (`Outcome` in `confirmed`, `disproved`, `inconclusive`). Both `confirmed` and `disproved` close as `DONE` with recorded evidence/commit so verified dead ends are never repeated; `inconclusive` stays active.
- **Log-driven tracks (`debug`, `survey`):**
  - `debug`: `issue.md` + append-only `notes/*.md` (`Type` in `repro`, `hypothesis`, `fix`, `verified`, `wontfix`).
  - `survey`: `topic.md` + append-only `notes/*.md` (`Type` in `search`, `screen`, `extract`, `complete`).

Never write a `Status:` header inside `plan.md`, `issue.md`, or `topic.md`. `gmap status` derives states (`READY`, `BLOCKED`, `IN_PROGRESS`, `STALE`, `OPEN`, `INVESTIGATING`, `DONE`, `ERROR`) and hides `DONE` items unless `--all` is passed.

## Whitelisted `goat/camp/` Safety

`goat/camp/` is gitignored and strictly CLI-owned. `camp-guard` enforces the exact whitelist `goat/camp/logs/*.log` and `goat/camp/cache/*.json`. Foreign files, unexpected directories, or hardlinks trigger `camp-foreign-file` (exit `1`). During `gmap check`, expired entries older than `[camp].ttl_days` (default `7`; `0` disables pruning) are removed safely. `gmap status` never prunes.

## Next Steps

- Look up every command and flag in the [CLI Reference](../reference/cli.md).
- Inspect the `goat/config.toml` schema and 5 core checks in [Config & Checks](../reference/gates.md).
- Copy tool and `lab` configurations from [Languages & Custom Checks](../recipes/index.md).
