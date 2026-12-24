# RFC: Two Domain Profiles (prod and lab) and Reference Archives

- **Date:** 2026-12-24
- **TL;DR:** Support exactly two domain profiles -- `prod` (default) and `lab` (covering both academic research and applied lab/R&D projects) -- with generic work-track engines, profile-driven DAG rules, single-source `sources.bib` + gitignored whitepaper PDF archives, and atomic literature notes.

## Problem / Trigger

Vibe v2 currently hardcodes a single software-delivery layout (`specs/`, `adrs/`, `rfcs/`, `works/{build,debug}/`) and lifecycle (`RFC -> ADR + Spec -> Build/Debug`). Real projects fall cleanly into two distinct archetypes based on where most time is spent:

1. **Product delivery (`prod`):** clear target requirements; optimizes clean architecture, tests, regression prevention, and reliable shipping.
2. **Research and lab discovery (`lab`):** covers both pure academic research (for example, `D:\fptu\_hoc-lieu\ky4\sriprj`) and applied research/lab projects that spend most of their time surveying, experimenting, and running PoCs (for example, `D:\projects\recon`).

Forcing a third hybrid profile blurs boundaries and encourages messy mixed `src/` trees. Research and lab workflows also pull large full-text whitepaper PDFs: committing PDFs bloats Git permanently, duplicating metadata across multiple index files causes drift, and re-reading raw PDFs every agent session wastes context and increases citation hallucination risk.

## Proposed Architecture & Options

- **Option A (Recommended) -- Two profiles (`prod`, `lab`) on top of the 3-command CLI:**
  - Keep `init`, `status`, and `check` unchanged as the only CLI verbs; add optional `vibe init --profile <prod|lab>` (default: `prod`).
  - Keep shared backbone layers identical in both profiles: `README.md`, `AGENTS.md`, `vibe/{config.toml,.gitignore,RULES.md,PROCESS.md,TERMS.md}`, `vibe/docs/stds/`, `vibe/docs/adrs/`, `vibe/docs/rfcs/{open,promoted,rejected}/`, `vibe/tools/checks/`, and `vibe/tmp/{logs,cache}/`.
  - Vary only domain knowledge folders, DAG rules, and `vibe/works/` tracks declared in `vibe/config.toml`:
    - `prod`: `docs/{stds,specs,adrs,rfcs}` and `works/{build,debug}`.
    - `lab`: `docs/{stds,design,adrs,lit/{surveys,papers},rfcs}`, `refs/{sources.bib,pdfs/}` (`pdfs/` gitignored), and `works/{survey,lab,deliver}` (track names configurable in `vibe/config.toml`).
  - Generalize `work.py` around two reusable config-declared track engines:
    - **plan-driven** (`plan.md` + `runs/*.md`) for `build`, `lab`, and `deliver`.
    - **log-driven** (`issue.md` or `topic.md` + `notes/*.md`) for `debug` and `survey`.
  - **Lab outcome semantics (`works/lab/`):** runs accept `confirmed`, `disproved`, or `inconclusive` (distinct from `build/` `pass`/`fail`/`partial`). Both `confirmed` and `disproved` close as `DONE` when backed by recorded evidence/commit so verified dead ends are preserved and future agent sessions never repeat failed experiments.
  - **Refined `refs/` and `lit/` design (single source of truth, Zotero/Better BibTeX + PRISMA-lite):**
    - `vibe/refs/sources.bib` (tracked): sole citation metadata registry using `author2024keyword` citekeys (no redundant `refs/index.md`).
    - `vibe/refs/pdfs/<citekey>.pdf` (gitignored): exact citekey filename matching `sources.bib`.
    - `vibe/docs/lit/papers/<citekey>.md` (tracked leaf, 0 outbound links, `<= 80` lines): atomic note distilled once from the PDF with header (`Citekey`, `Year`, `Venue`, `Access`, `Tags`), problem/core idea, method/setup, verified numbers with page anchors such as `(Table 2, p. 6)` or `[abstract-only]`, and limitations/relevance.
    - `vibe/docs/lit/surveys/<topic>.md` (tracked): synthesis matrix comparing papers (linking down to `../papers/<citekey>.md`), consensus/contradictions, and research gaps feeding `design/` and `labs/`.
    - `vibe/works/survey/<YYYY-MM-DD>-<slug>/` (tracked log-driven): `topic.md` (queries, sources, inclusion/exclusion criteria) plus append-only `notes/` recording kept/rejected papers and reasons so future sessions skip repeated filtering.
  - **Non-invasive recommended external layout for `lab` repos (Wilson et al. + CCDS v2 + Research Compendium sweet spot):**
    - Vibe governs `vibe/` and embeds principles in `RULES.md` and `docs/stds/{citations,experiments}.md` without forcing ML frameworks (Hydra/DVC/PyTorch).
    - Recommended layout outside `vibe/`: `src/<pkg>/` (clean reusable core protected by fast smoke tests in `tests/`), `labs/` (disposable experiment sandboxes; strict one-way `labs/ -> src/` -- `src/` must never import from `labs/`), `configs/` (experiment configs, no hardcoded parameters), `data/{raw,processed}/` (immutable read-only `raw/`, heavy data gitignored + tracked `data/manifest.json` checksums), `artifacts/` (gitignored weights/outputs), and optional `paper/` (manuscript + figures + tables for academic projects).
    - When a `lab` repo matures into stable maintenance, switch `profile = "prod"` in `vibe/config.toml` seamlessly because `adrs/`, `rfcs/`, `stds/`, and `RULES.md` share the same layout.
  - Generalize `markdown-dag` to read the active profile DAG map (for `lab`: `works` -> `design` -> `adrs` -> `lit/surveys` -> `lit/papers` leaf and `rfcs/promoted` leaf; `rfcs/open` quarantined).
  - Reference whitepapers by citekey in inline backticks (matching `vibe/refs/sources.bib` and `vibe/refs/pdfs/<citekey>.pdf`) rather than relative links, and exclude `vibe/refs/pdfs/` from `markdown-dag` and `safety` (keeping `safety` probing only the binary header prefix).
  - Pros: crisp `prod`/`lab` distinction, eliminates hybrid `src/` bloat, prevents Git PDF bloat and metadata drift. Cons: introduces profile schema fields in `vibe/config.toml` and modular templates.
- **Option B -- Three profiles or manual standalone templates:**
  - Pros: extra label or zero CLI changes. Cons: duplicates concepts across profiles, encourages mixing sandbox code into `src/`, or loses automated DAG and safety checks.

## Open Questions for Design Alignment

- Confirm default name of the third `lab` output track (`deliver/` vs `output/` vs `write/`, configurable in `vibe/config.toml`).
- Decide whether a starter `vibe/tools/checks/` script should verify citekey parity between `vibe/docs/lit/papers/*.md` and `vibe/refs/sources.bib`.
- Confirm whether `recon` uses the single-repo `labs/` vs `src/<pkg>/` split or separates into a `lab` repo plus a `prod` repo.

## Promotion Criteria

- Maintainer confirms the `deliver/` track default, `sources.bib` check preference, and control-mode defaults from `2026-12-24-control-modes-and-agent-reviewers.md`, then promotes the approved design into a dated ADR under `vibe/docs/adrs/` and updated feature specs before coding `0.3.0`.
