# ADR: Quarantined Brainstorm Threads Under `goat/map/rfcs/threads/`

- **Status:** Accepted
- **Date:** 2026-12-28
- **Related:** [v2 Markdown Context OS and Minimal 3-Command CLI](2026-12-24-v2-markdown-context-os-and-minimal-cli.md)

## Context

`goat/map/rfcs/{open,promoted,rejected}/` captures shaped proposals moving through a lifecycle, while `goat/camp/` is gitignored TTL-pruned scratch space. Free-form brainstorming sessions that produce discussion context without forming a concrete proposal had no dedicated tracked location. Adding an unregistered folder under `goat/map/` would classify it as `OTHER` in `markdown-dag`, bypassing quarantine rules.

## Decision

1. Add `goat/map/rfcs/threads/` as a fourth folder under `goat/map/rfcs/` for tracked, non-normative discussion and brainstorm notes (no separate top-level folder under `goat/map/`).
2. Classify `goat/map/rfcs/threads/` as `RFC_THREAD` in `markdown-dag` for both `prod` and `lab` profiles:
   - Forbid inbound links from outside `rfcs/open/` and `rfcs/threads/` (`rule="dag-rfc-thread-link"`).
   - Allow `RFC_THREAD -> RFC_THREAD` links and `RFC_OPEN -> RFC_THREAD` links so related discussions connect and shaped RFCs can cite origin notes.
   - Forbid `RFC_THREAD` links into canonical docs (`dag-forbidden-link`) and into `rfcs/open/` (`dag-rfc-open-link`); use inline backticks instead.
   - Inherit `rfc-status-line` enforcement forbidding `- **Status:**` metadata lines under `goat/map/rfcs/`.
3. Scaffold empty `goat/map/rfcs/threads/` in `baa init` for both `prod` and `lab` profiles (including `--local`).
4. Update `LAWS.md`, `LEGEND.md`, `README.md`, matching `init` templates, and feature specs. Keep `AGENTS.md` boot rule ("Do not preload `goat/map/rfcs/`") unchanged so discussion threads cost zero context tokens unless requested.

## Consequences

- `goat/map/` stays compact with three pillars (`specs/` or `briefs/`, `adrs/`, and non-normative `rfcs/`).
- Raw discussions remain searchable in Git history without polluting `baa status` tracks or risking accidental implementation as normative rules.
- Mature insights can move selectively into `goat/map/rfcs/open/` (linking back to the origin thread) or directly into an ADR/spec.
