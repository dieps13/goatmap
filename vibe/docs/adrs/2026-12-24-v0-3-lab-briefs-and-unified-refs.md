# ADR: v0.3 Lab Briefs and Unified Refs Layout

- **Status:** Accepted
- **Date:** 2026-12-24
- **Supersedes:** [v0.3 Lab Protocol Folder and Group Validation](2026-12-24-v0-3-lab-protocol-folder.md) (renames `vibe/docs/protocol/` to `vibe/docs/briefs/` and unifies `vibe/docs/lit/` into `vibe/refs/`)

## Context

In the `0.3.0` `lab` profile, `vibe/docs/protocol/` stood out as longer than peer short plural directories (`adrs/`, `rfcs/`, `stds/`), and external literature was split across two locations: Markdown notes/surveys under `vibe/docs/lit/{papers,surveys}/` and BibTeX/PDF assets under `vibe/refs/{sources.bib,pdfs/}`.

Keeping project-authored docs separate from external references simplifies both navigation and DAG rules while keeping `vibe/docs/` symmetric between `prod` and `lab`.

## Decision

1. **Rename `vibe/docs/protocol/` to `vibe/docs/briefs/`:**
   - Replace DAG category `PROTOCOL` with `BRIEF` and rule `protocol-missing-section` with `brief-missing-section`.
   - Preserve directory-group validation for `## Hypotheses & Kill Criteria` (`vibe/docs/briefs` for root files and each `vibe/docs/briefs/<study>` subfolder), supporting single-file briefs and modular full-name files (`problem-statement.md`, `research-questions.md`, `hypotheses.md`, `methodology.md`).
2. **Unify literature under `vibe/refs/` (remove `vibe/docs/lit/`):**
   - Place tracked paper notes in `vibe/refs/papers/<citekey>.md` (`REF_PAPER` leaf, rule `ref-missing-section`) and synthesis matrices in `vibe/refs/surveys/<slug>.md` (`REF_SURVEY`).
   - Keep `vibe/refs/sources.bib` (tracked) and `vibe/refs/pdfs/` (gitignored, excluded from full scanning, blocked from direct relative Markdown links via `dag-refs-pdf-link`) unchanged in place.
3. **Preserve 1-to-1 `vibe/docs/` symmetry across profiles:**
   - `prod`: `vibe/docs/{adrs,rfcs,specs,stds}/`
   - `lab`: `vibe/docs/{adrs,briefs,rfcs,stds}/` + `vibe/refs/{papers,pdfs,sources.bib,surveys}/`
4. **Split external `labs/` recommendation into `scripts/` and `notebooks/`:**
   - `scripts/` holds runnable Python pipelines and experiment drivers.
   - `notebooks/` holds interactive `.ipynb` exploration and plotting (outputs stripped before commit).
   - Both import one-way into `src/<pkg>/`.

## Consequences

- `vibe/docs/` holds only project-authored governance and contracts in four short plural folders in both profiles.
- All external literature metadata, PDFs, paper notes, and surveys live together under `vibe/refs/` with no change to `REFS_PDFS_REL_PATH` or `vibe/.gitignore`.
- Earlier append-only ADRs and promoted RFCs remain untouched for history.
