# Feature Spec: Markdown DAG (`markdown-dag`)

- **ADR:** [v2 Markdown Context OS and Minimal 3-Command CLI](../../../adrs/2026-12-24-v2-markdown-context-os-and-minimal-cli.md)
- **Standards:** [text-style.md](../../../stds/text-style.md), [testing.md](../../../stds/testing.md)

## Contract

`markdown-dag` MUST validate all repository Markdown files (and walk `vibe/` directly so `--local` excluded docs are still checked, while excluding `vibe/tmp/`):

- **Links and anchors:** Resolve relative links and `#anchor` slugs outside fenced code blocks, inline code, and HTML comments. Report broken links, missing anchors, path escapes, and unclosed code fences.
- **5-layer one-way DAG** (when `[dag].enforce = true`):
  - `README` -> `AGENTS`, `OTHER`.
  - `AGENTS` -> `PROCESS`, `RULES`, `TERMS`.
  - `PROCESS` -> `RULES`, `TERMS`, `STDS`; `RULES` -> `TERMS`, `STDS`.
  - `SPEC_RELEASE` -> `SPEC_FEATURE`, `ADR`; `SPEC_FEATURE` -> `SPEC_FEATURE`, `ADR`, `STDS`.
  - `ADR` -> older or same-day acyclic `ADR`, `RFC_PROMOTED`.
  - `WORKS` -> `SPEC_RELEASE`, `SPEC_FEATURE`, `ADR`, `STDS` (same work-item links allowed; cross-work-item and inbound `WORKS` links forbidden).
  - Leaves (`TERMS`, `STDS`, `RFC_PROMOTED`, `RFC_REJECTED`) -> zero outbound links; `RFC_OPEN` -> zero canonical outbound links and zero inbound links from outside `rfcs/open/`.
- **Cycle detection:** Run deterministic 3-color DFS across `.md` -> `.md` links and fail on any directed cycle.
- **Core budgets:** Enforce `[budgets]` line caps (`AGENTS.md`, `vibe/RULES.md`, `vibe/PROCESS.md`, `vibe/TERMS.md`) and `max_bytes`.
- **Doc hygiene:**
  - `vibe/docs/rfcs/`: forbid `- **Status:**` metadata lines.
  - `vibe/docs/adrs/`: require `## Decision`.
  - `vibe/docs/specs/features/`: require `## Acceptance Criteria`.
  - Skip link/hygiene checks on template files whose basename starts with `_` (still check unclosed fences).

## Acceptance Criteria

- Valid 5-layer Markdown trees pass with exit `0`, including same-day acyclic ADR links and `--local` excluded `vibe/` docs.
- Broken links, missing anchors, unclosed fences, forbidden upward/leaf/open-RFC/works links, directed cycles, budget overruns, RFC status lines, and missing ADR/spec headings fail with exit `1`.
- Symlink/reparse, git, safety, or config errors return exit `2`.
