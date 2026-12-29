# Feature Spec: Markdown DAG (`markdown-dag`)

- **ADRs:** [Pure Plugin-First Distribution and Composable Capabilities Config](../../../adrs/2026-12-30-pure-plugin-and-capabilities-config.md), [v0.3 Lab Briefs and Unified Refs Layout](../../../adrs/2026-12-24-v0-3-lab-briefs-and-unified-refs.md)
- **Standards:** [text-style.md](../../../../craft/text-style.md), [testing.md](../../../../craft/testing.md)

## Contract

`markdown-dag` MUST validate all repository Markdown files (and walk `goat/` directly so `--local` excluded docs are still checked, while excluding `goat/camp/` and `literature/archive/`):

- **Links and anchors:** Resolve relative links and `#anchor` slugs outside fenced code blocks, inline code, and HTML comments. Report broken links, missing anchors, path escapes, and unclosed code fences.
- **Shared DAG rules** (when `[dag].enforce = true`):
  - `README` -> `AGENTS`, `OTHER`.
  - `AGENTS` -> `TRAIL`, `LAWS`, `LEGEND`.
  - `TRAIL` -> `LAWS`, `LEGEND`, `CRAFT`; `LAWS` -> `LEGEND`, `CRAFT`.
  - Leaves (`LEGEND`, `CRAFT`, `RFC_PROMOTED`, `RFC_REJECTED`) -> zero outbound links; `RFC_THREAD` -> `RFC_THREAD` only (zero canonical or `RFC_OPEN` links; inbound links forbidden outside `rfcs/open/` and `rfcs/threads/`, rule `dag-rfc-thread-link`); `RFC_OPEN` -> `RFC_OPEN` and `RFC_THREAD` only (zero canonical outbound links and zero inbound links from outside `rfcs/open/`).
  - `OTHER` -> `OTHER`, `README`, `AGENTS`.
  - Inbound links into `TRACKS` from outside `goat/tracks/` and cross-work-item links are forbidden.
- **Unified capability-driven DAG map** (driven solely by `[capabilities]`):
  - `SPEC_RELEASE` (`specs`) -> `SPEC_FEATURE`, `ADR`.
  - `SPEC_FEATURE` (`specs`) -> `SPEC_FEATURE`, `ADR`, `CRAFT`.
  - `BRIEF` (`briefs`, `goat/map/briefs/`) -> `BRIEF`, `SPEC_FEATURE`, `ADR`, `LIT_SURVEY`, `LIT_FINDING`, `CRAFT` (allowing hybrid briefs to link normative feature specs).
  - `ADR` -> older or same-day acyclic `ADR`, `LIT_SURVEY`, `LIT_FINDING`, `RFC_PROMOTED`.
  - `TRACKS` -> `SPEC_RELEASE`, `SPEC_FEATURE`, `BRIEF`, `ADR`, `LIT_SURVEY`, `LIT_FINDING`, `CRAFT` (plus same work-item links).
  - `LIT_SURVEY` (`literature`, optional `literature/surveys/`) -> `LIT_SURVEY`, `LIT_FINDING`.
  - `LIT_FINDING` (`literature`, `literature/findings/`) -> leaf (zero outbound links; cite whitepapers via inline backtick citekeys matching `literature/sources.bib`).
  - `dag-lit-archive-link`: always enforced regardless of enabled capabilities; forbid direct relative Markdown links into `literature/archive/` or `goat/literature/archive/`; reference PDFs by backtick citekey instead.
- **Cycle detection:** Run deterministic 3-color DFS across `.md` -> `.md` links and fail on any directed cycle.
- **Core budgets:** Enforce `[budgets]` line caps (`AGENTS.md`, `goat/LAWS.md`, `goat/TRAIL.md`, `goat/LEGEND.md` when present) and `max_bytes`.
- **Doc hygiene (capability-scoped):**
  - `goat/map/rfcs/`: forbid `- **Status:**` metadata lines.
  - `goat/map/adrs/`: require `## Decision`.
  - `goat/map/specs/features/` (when `specs` enabled): require `## Acceptance Criteria`.
  - `goat/map/briefs/` (when `briefs` enabled): require `## Hypotheses & Kill Criteria` in at least one non-template Markdown file per brief group (`goat/map/briefs` for root files and each `goat/map/briefs/<study>` subfolder), reporting `brief-missing-section` on the missing group path.
  - `literature/findings/` (when `literature` enabled): require `## Key Numbers & Claims` (`finding-missing-section`).
  - Skip link/hygiene checks on template files whose basename starts with `_` (still check unclosed fences).

## Acceptance Criteria

- Valid capability combinations (`specs`, `briefs`, `literature`, or all three) pass with exit `0`, including `BRIEF -> SPEC_FEATURE` in hybrid repos, same-day acyclic ADR links, and `--local` excluded `goat/` docs.
- `literature/archive/` is excluded from `markdown-dag` scanning, and relative links targeting `literature/archive/` fail with `dag-lit-archive-link` (exit `1`) under every configuration.
- Broken links, missing anchors, unclosed fences, forbidden upward/leaf/open-RFC/thread-RFC/works links, directed cycles, budget overruns, RFC status lines, missing ADR `## Decision`, missing spec `## Acceptance Criteria`, `brief-missing-section`, and `finding-missing-section` fail with exit `1`.
- Symlink/reparse, git, safety, or config errors return exit `2`.
