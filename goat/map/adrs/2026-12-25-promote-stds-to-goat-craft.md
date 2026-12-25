# ADR: Promote Standards to `goat/craft/`

- **Status:** Accepted
- **Date:** 2026-12-25
- **Supersedes:** [Mountain Goat Layout and Root Literature Archive](2026-12-25-mountain-goat-layout-and-literature.md) (standards folder placement and naming only)

## Context

After adopting the Mountain Goat layout, `goat/map/stds/` remained mismatched in both placement and naming:

1. `goat/map/` holds project-specific design maps (`specs/` or `briefs/`, `adrs/`, `rfcs/`), while topic playbooks (`commit`, `decisions`, `swarm`, `testing`, `text-style`) are leaf companions to `goat/LAWS.md` and `goat/TRAIL.md`.
2. In the one-way Markdown DAG, `LAWS.md` and `TRAIL.md` linked down into `goat/map/stds/*.md` even though they never link into `specs/`, `adrs/`, or `rfcs/`.
3. The abbreviated name `stds` felt generic beside `LAWS.md`, `TRAIL.md`, `LEGEND.md`, `map/`, `tracks/`, `gear/`, and `camp/`.

## Decision

1. Promote `goat/map/stds/` to `goat/craft/` (same level as `map/`, `tracks/`, `gear/`, and `camp/`), evoking trailcraft/mountaincraft techniques for handling specific terrain without slipping.
2. Sync `catalog/stds/` to `catalog/craft/` so users copy `catalog/craft/*.md` directly into `goat/craft/`. Keep `catalog/checks/` unchanged in this batch.
3. Rename packaged template `src/goatmap/assets/templates/stds_template.md.tmpl` to `craft_template.md.tmpl`, scaffolding `goat/craft/_template.md` across both `prod` and `lab` profiles (default and `--local`).
4. Update `markdown-dag` to classify `goat/craft` as leaf category `CRAFT` (replacing `STDS` on `goat/map/stds`), preserving zero outbound links and existing layer directions.
5. Keep prior ADRs (`2026-12-16` through `2026-12-25-mountain-goat-layout-and-literature.md`) and promoted RFCs unchanged as append-only history.

## Consequences

- `goat/map/` contains strictly project maps (`specs/` or `briefs/`, `adrs/`, `rfcs/`).
- Links from `goat/LAWS.md` and `goat/TRAIL.md` become shorter (`craft/*.md`) and match their sibling relationship cleanly.
- Existing repositories using `goat/map/stds/` must move those files to `goat/craft/` and update relative links.
