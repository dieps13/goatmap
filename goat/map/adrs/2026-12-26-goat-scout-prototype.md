# ADR: Goat Scout Brownfield Onboarding Prototype (v1)

- **Status:** Accepted
- **Date:** 2026-12-26
- **Related:** [v2 Markdown Context OS](2026-12-24-v2-markdown-context-os-and-minimal-cli.md)
- **Promoted RFC:** [Goat Scout Brownfield Onboarding and Interactive Tour](../rfcs/promoted/2026-12-26-goat-scout-brownfield-tour.md)

## Context

Applying Goatmap to an existing codebase (brownfield refactoring) creates upfront friction because `baa init` scaffolds an empty governance shell without inspecting the repository's toolchain, dependency structure, refactor hotspots, or legacy Markdown conflicts. At the same time, Goatmap's core CLI must keep its minimal 3-command surface (`baa init`, `baa status`, `baa check`), zero runtime dependencies (`dependencies = []`), and strict `markdown-dag` / `camp-guard` invariants.

## Decision

1. Ship a zero-dependency prototype under `skills/goat-scout/` consisting of three files: `SKILL.md`, `scout.py` (Python `>= 3.11` stdlib only), and `viewer.html` (self-contained offline HTML/CSS/SVG/JS, no local HTTP server or Node/React toolchain).
2. Keep `src/goatmap/` core CLI commands and `goat/config.toml` schema unchanged in v1, and keep `markdown-dag` strict on legacy Markdown (Direction A) while reporting pre-flight conflicts upfront in `scout.py`.
3. Write default ephemeral survey JSON and rendered HTML artifacts to the OS temporary directory (never under `goat/camp/`, which whitelists `logs/*.log` and `cache/*.json` only, and never into git-tracked repository paths).
4. Defer renaming `skills/goatmap/` to `skills/goat-trail/` to a dedicated follow-up batch after the `skills/goat-scout/` prototype is validated on real brownfield repositories.

## Consequences

- Existing users and tests targeting `skills/goatmap/` remain completely unaffected while all five `./skills/` plugin manifests immediately discover `skills/goat-scout/`.
- `scout.py` stays pure ASCII and stdlib-only, passing `ruff` and `pytest` without introducing third-party runtime dependencies or Tree-sitter/Node build maintenance.
- Browser `file://` security policies prevent runtime reads of local disk files, so `scout.py --render` embeds all displayed JSON safely inside the rendered HTML file.
