# RFC: Goat Scout Brownfield Onboarding and Interactive Tour

- **Date:** 2026-12-26
- **TL;DR:** Add a zero-dependency brownfield scouting workflow and self-contained HTML animated goat tour under `skills/goat-scout/` (paired with `skills/goat-trail/`) to survey existing repositories before running `baa init`.

## Problem / Trigger

Applying Goatmap to an existing repository is rougher than starting greenfield:

- `baa init` creates a blank scaffold without detecting the repository stack, lint/typecheck/test commands, sensitive config files, or baseline architecture.
- `baa status --map` emits a flat 2048-byte symbol list without dependency edges, import cycles, or git churn hotspots.
- `markdown-dag` scans all git-tracked `.md` files immediately, so pre-existing doc debt can fail `baa check` before refactoring starts.

This proposal takes inspiration from `https://github.com/KnowifyLab/Understand-Anything` (multi-stage scan -> knowledge graph -> guided tour), adapted to Goatmap's zero-dependency stdlib and Markdown-first architecture without adding a React/Node runtime to core or running per-file LLM sweeps across hundreds of files.

## Proposed Design

1. **Skill pair under shared `./skills/` manifests:**
   - Add `skills/goat-scout/` for read-only repository recon, interactive mountain-ledge goat tour, loose-rock and blast-radius inspection, pre-flight audit, and `init-blueprint.json` proposal, with one-way handoff to `skills/goat-trail/`.
   - Rename `skills/goatmap/` to `skills/goat-trail/` for daily operations (`baa init`, `baa status`, `baa check`, `packs/` selection, and the 2-Gate workflow).
   - All five plugin manifests (`.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`, `.cursor-plugin/plugin.json`, `opencode.json`, and `gemini-extension.json`) already discover `./skills/`.
   - Keep `baa` CLI commands clean (`baa init`, `baa status`, `baa check`, with optional `baa scout` considered only after real-repo validation). Tagline: "Scout the cliff. Stake the trail. Check every ledge."
2. **Zero runtime dependencies and minimal 3-file footprint (Python >= 3.11 stdlib + local browser):**
   - Keep `skills/goat-scout/` to three files (~500-650 lines total): `SKILL.md` (~70 lines), `scout.py` (~250-350 lines using stdlib `ast`, `json`, `re`, `subprocess`, `tomllib`, `pathlib`, and `webbrowser`), and `viewer.html` (~200-250 lines, ~15 KB).
   - **Deterministic scout script (`scout.py`, 0 LLM tokens):** Use `git ls-files -z` (UTF-8/Windows safe) and `git log` via `subprocess` (`shell=False`), toolchain detection with `tomllib`/`json`/`re` (`pyproject.toml`, `package.json`, `Cargo.toml`, `go.mod`, `Makefile`, `.github/workflows/`), Python `ast` plus comment-stripped regex for TS/JS/Go/Rust/Java/C# module-level dependency graphs (15-40 modules rather than raw file graphs), lightweight alias and workspace resolution (`tsconfig.json` after stripping JSONC comments/trailing commas, `package.json#workspaces`, `go.mod`, `pyproject.toml`), and non-code files (`Dockerfile`, CI workflows, manifests, `README.md`, SQL) in the same map. Pre-compute topology signals: scored `entryPointCandidates` (`README.md` +5, standard entry filenames +3, root/depth-1 +1, high fan-out +1, low fan-in +1), `fanIn`/`fanOut`, `bfsOrder` from the top code entrypoint, directory-group `interGroupImports` and `intraGroupDensity`, folder-pattern hints, tightly coupled clusters (`A <-> B`), DFS/BFS cycles and blast radius, git churn hotspots, heuristic `tested_by` (`production -> test` path pairing, labeled explicitly as heuristic), optional 1-hop diff risk summary when changes exist (`changedNodes`, 1-hop `affectedNodes`, `affectedLayers`, `unmappedFiles`, flagging complex changes, cross-layer > 1, blast radius > 5, or unmapped files), and read-only pre-flight conflict checks (`AGENTS.md`, `README.md`, `.githooks/`, tracked `.md` files). Keep the schema minimal: 5 node types (`module`, `entry`, `config`, `docs`, `infra`) and 3 edge types (`imports`, `cycle`, `tested_by`), plus `gitCommitHash` for `fresh`/`dirty`/`stale` status. Emit `survey.json`, which `goat-trail` agents can also query for quick module and blast-radius lookups (with freshness warnings) before drafting refactor `plan.md` files.
   - **Agent synthesis + deterministic validation (skill layer):** Perform a single-pass module-level synthesis (no per-file `file-analyzer` LLM batches) reading `survey.json` and key entrypoints to generate `tour.json` (5-8 guided stops) and `init-blueprint.json` (recommended `--profile`/`--mode`/`--local`, drafted `[commands]` and `[protected].files` for `goat/config.toml`, matching `packs/craft/` and `packs/gear/`, plus draft `ADR-000` baseline architecture and safe refactor seams). Auto-match tour narration language to the user's conversation language while keeping standard English technical terms. Run a mandatory Python `validate_tour()` step before rendering HTML to verify 100% of `nodeIds` in `tour.json` exist in `survey.json`, rejecting empty steps or order gaps.
   - **Single-file self-contained HTML viewer and playful goat guide (no Node/React/CDN, no localhost HTTP server or token gate):** Embed all rendered JSON safely inside `<script type="application/json">` at `--render` time (escaping `</script>`) so browser `file://` CORS never blocks display, open directly offline via `webbrowser.open()`, show a `gitCommitHash` freshness badge (`fresh`/`dirty`/`stale`) plus a 3-mode depth switch (`Overview`, `Tour`, `Deep Dive`) in the header, and render a layered mountain-ledge map with pure JS and inline SVG. Animate an inline SVG goat mascot (`CSS @keyframes` plus curved hops along dependency edges via `Next`/`Prev`, arrow keys, or clickable component pills inside the `Tour` tab) with terrain-reactive expressions:
     - `Solid Ledge` (clean, tested module): relaxed goat grazing with an ear wiggle.
     - `Loose Rock` (cycle, God module, high churn, or untested hotspot with no heuristic `tested_by` edge): startled hop plus speech bubble (`"Baa! Loose rock here..."`) explaining refactor risk.
     - `Trailhead Check` (legacy `.md` or hook conflicts from pre-flight): goat wearing a hard hat pointing to exact items to fix before `baa init`.
     - Honor `prefers-reduced-motion` and provide an animation toggle.
     - Use terrain terms (`Solid Ledge`, `Loose Rock`, `Rockslide Zone`, `Trailhead Check`, `Stake the Trail`), three side tabs (`Tour`, `Blast Radius`, `Init Blueprint`), and keep ephemeral HTML/JSON artifacts in gitignored or temp paths so user repositories stay clean.
3. **Strict `markdown-dag` on legacy docs (Direction A):**
   - Keep `markdown-dag` strict with no schema changes to `goat/config.toml` (no `[dag].ignore_paths`).
   - Run a read-only pre-flight check in `goat-scout` and report exact legacy `.md` violations and hook/file conflicts before `baa init` so users fix them intentionally.

## Options & Trade-offs

- **Skill structure:**
  - *Split `skills/goat-scout/` + `skills/goat-trail/` (chosen):* Clear activation triggers, shared `./skills/` manifests, clean handoff; requires a coordinated doc/test update when renaming `skills/goatmap/`.
  - *Single `skills/goatmap/` skill:* Avoids a rename, but bloats daily `baa` prompts and blurs read-only repo exploration with bootstrap workflows.
  - *New `baa scout` CLI subcommand immediately:* Tight CLI integration, but expands the minimal 3-command contract before validating the workflow on real repositories.
- **Analysis granularity:**
  - *Single-pass module-level synthesis (chosen):* Runs once over `survey.json` (15-40 modules) with deterministic `validate_tour()` checks; low token cost and simple maintenance.
  - *Per-file LLM batch pipeline:* Higher per-symbol detail, but causes heavy token burn and requires multi-script checkpoint, retry, and symbol-loss machinery.
- **Parsing and UI stack:**
  - *Python stdlib + single-file HTML/SVG (chosen):* Preserves zero runtime dependencies, ~15 KB offline browser UX, and roughly 85-95% module-graph accuracy; beats Mermaid.js (static, no animated hopping guide) and terminal TUI (cluttered dependency graphs on Windows), while accepting misses on some dynamic imports/re-exports.
  - *React Flow/ELK + Tree-sitter:* Smoother layouts on giant graphs and higher AST fidelity, but breaks the zero-dependency rule and introduces Node build maintenance.
- **Legacy Markdown handling:**
  - *Direction A -- strict `markdown-dag` plus scout pre-flight report (chosen):* Preserves invariants and `goat/config.toml` simplicity; doc-heavy legacy repos must fix flagged Markdown debt upfront.
  - *Direction B -- opt-in `[dag].ignore_paths`:* Faster first green `baa check` on doc-heavy repos, but risks gate weakening and schema growth.

## Out of Scope (v1)

- No edits to `src/goatmap/` core CLI or `goat/config.toml` schema in v1.
- No third-party Python or Node/React dependencies.
- No local HTTP server, no file/function-level graphs (>40 nodes), and no repo-wide `code-lessons`.
- No before/after refactor diff viewer in v1 (deferred until single-snapshot scouting is proven).

## Promotion Criteria

- Prototype `skills/goat-scout/` validated on at least 2 real brownfield repositories (Python and JS/TS or multi-language) demonstrating accurate blueprint generation and clean first-run `baa check`.
- Confirmed pure-ASCII, zero-dependency implementation with ephemeral HTML/JSON kept out of git-tracked paths.
- `validate_tour()` proven to reject hallucinated node IDs, empty steps, and order gaps, and heuristic `tested_by` links are labeled clearly as heuristic in the UI.
- Complete migration inventory for renaming `skills/goatmap/` to `skills/goat-trail/` across `README.md`, plugin docs, and tests.
- Approved ADR and feature spec at Gate 1 before modifying `skills/` or `src/goatmap/`.
