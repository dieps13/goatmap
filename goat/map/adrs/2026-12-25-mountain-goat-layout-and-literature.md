# ADR: Mountain Goat Layout and Root Literature Archive

- **Status:** Accepted
- **Date:** 2026-12-25
- **Supersedes:** [Rebrand Vibe to GoatMap](2026-12-25-rebrand-to-goat-map.md) (layout, vocabulary, and env/fence naming; distribution `goat-map`, CLI `gmap`, and package `src/goatmap/` remain unchanged)

## Context

After rebranding to GoatMap (`goat-map` / `gmap` / `goat/`), two usability tensions remained:

1. Generic directory names (`docs/`, `works/`, `tools/checks/`, `tmp/`) did not reflect the GoatMap identity (a mountain goat crossing steep terrain and leaving a clear trail), and `tools/checks/` added an unnecessary nesting level.
2. Under the `lab` profile, `goat/refs/pdfs/` and `goat/refs/papers/` buried research sources deep inside governance config and named folders by file format (`pdfs/`) rather than role (original archived sources vs distilled findings and reusable takeaways).
3. Identifiers such as `GOATMAP_ALLOW_PROTECTED`, `<!-- goatmap:start -->`, and `<<<GOATMAP_MAP:...>>>` were overly verbose or repeated `MAP`.

## Decision

1. Keep the single self-contained `goat/` governance layout for both default `gmap init` and `gmap init --local` (leaving only `README.md`, `AGENTS.md`, and `.githooks/pre-commit` at the root in default mode):
   - `goat/config.toml` (`version = 2`), `goat/.gitignore`, `goat/LAWS.md` (protected in `guided`/`strict`), `goat/TRAIL.md` (protected in `strict`), `goat/LEGEND.md` (zero-link leaf).
   - `goat/map/`: `prod` uses `specs/{releases,features/core}/`; `lab` uses `briefs/`; both share `adrs/`, `rfcs/{open,promoted,rejected}/`, and `stds/`.
   - `goat/tracks/`: `prod` uses `{build,debug}/`; `lab` uses `{survey,lab,deliver}/` (configured via `[tracks]`).
   - `goat/gear/`: single-level repo-specific Python checks (`*.py`, run by `gear-checks`).
   - `goat/camp/`: CLI-owned ephemeral `logs/*.log` and `cache/*.json` (configured via `[camp]`, enforced by `camp-guard`).
2. Place `lab` literature at the repository root in default mode (`literature/`) and inside `goat/literature/` in `--local` mode:
   - `literature/.gitignore` (ignores `archive/`).
   - `literature/sources.bib` (tracked single-source BibTeX registry).
   - `literature/archive/` (gitignored original whitepapers, reports, or books `<citekey>.pdf`; blocked from direct Markdown links via `dag-lit-archive-link` and skipped from full-body `safety` scanning).
   - `literature/findings/` (tracked 1-1 leaf notes `<citekey>.md` requiring `## Key Numbers & Claims`, with `## Findings` and `## Takeaways & Reuse`).
   - `literature/surveys/` (tracked synthesis matrices `<slug>.md`).
3. Shorten core identifiers and align check/config names:
   - `GOAT_ALLOW_PROTECTED=1`, `<!-- goat:start -->` / `<!-- goat:end -->`, `<<<GOAT_MAP:{nonce}>>>` / `<<<END_GOAT_MAP:{nonce}>>>`.
   - Core checks: `markdown-dag`, `camp-guard`, `safety`, `protected-files`, `gear-checks`.
   - Config `[budgets]`: `agents_max_lines`, `laws_max_lines`, `trail_max_lines`, `legend_max_lines`, `max_bytes`.
   - Config sections: `[camp]` and `[tracks]`; status output heading `TRACKS:` and JSON key `tracks` (`item_id`).
4. Keep zero runtime dependencies (`dependencies = []`), `__version__ = "0.3.1"`, the 3-command CLI (`init`, `status`, `check`), and the 4 one-way `tach.toml` modules. Preserve prior ADRs (`2026-12-16` through `2026-12-25-rebrand-to-goat-map.md`) and promoted RFCs unchanged as append-only history.

## Consequences

- Default and `--local` share one clean `goat/` layout with root `AGENTS.md` and `README.md` (carrying the mountain-goat origin story).
- Researchers get clear separation between original archived sources (`literature/archive/`) and distilled reusable knowledge (`literature/findings/`).
- Existing repositories using `goat/{RULES,PROCESS,TERMS}.md`, `goat/docs/`, `goat/works/`, `goat/tools/checks/`, `goat/tmp/`, or `goat/refs/` must migrate paths, config keys, fences, and `GOAT_ALLOW_PROTECTED` when upgrading.
