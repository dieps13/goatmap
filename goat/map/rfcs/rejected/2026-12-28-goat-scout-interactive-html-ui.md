# RFC: Interactive HTML and Animated UI for Goat Scout

- **Date:** 2026-12-28
- **TL;DR:** Reject shipping a self-contained animated HTML/SVG/gamified browser viewer (`viewer.html`) inside `skills/goat-scout/`; retain only the zero-dependency static scan, Markdown briefing, and terminal impact/diff radar.

## Proposal Evaluated

Across prototype iterations (layered mountain-ledge v1, topographic cartography v2, and gamified 5-scene "The Climb" scrollytelling), `skills/goat-scout/viewer.html` rendered `survey.json`, `tour.json`, and `init-blueprint.json` as an interactive offline web application with an animated SVG mountain-goat guide, physics toys, and pan/zoom node graphs.

## Reason for Rejection

1. **Drift from Goatmap core:** Goatmap is a minimal, Markdown-first Context OS designed to live cleanly inside git, terminals, and coding agents. Building and polishing animated browser UIs pulls maintenance effort away from deterministic governance checks and clarity.
2. **High maintenance for low agent value:** A 50-80 KB frontend HTML/CSS/SVG/JS template requires visual layout tuning across viewport sizes, font stacks, and reduced-motion modes, yet coding agents consume concise Markdown/JSON rather than animated pages.
3. **Overlap with IDE and terminal workflows:** Developers auditing blast radius, cycles, or pre-flight conflicts before refactoring get faster, cleaner answers from a bounded Markdown briefing (`brief.md`) and targeted CLI flags (`--impact`, `--diff`) than from clicking through animated scenes.

## What Is Retained

- The zero-dependency Python `>= 3.11` stdlib static scanner (`skills/goat-scout/scout.py`) emitting `survey.json` (`schemaVersion: 1`).
- Dependency/cycle extraction, reverse-BFS blast radius, git churn, heuristic `tested_by` pairing, 1-hop `diffRisk`, read-only pre-flight checks, and draft `baa init` blueprints.
- Direction A keeping `markdown-dag` strict on legacy Markdown with upfront `path:line` conflict reporting.
