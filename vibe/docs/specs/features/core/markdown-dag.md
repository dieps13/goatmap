# Feature Spec: Markdown DAG (`markdown-dag`)

- **ADRs:** [v0.3 Profiles and Control Modes](../../../adrs/2026-12-24-v0-3-profiles-and-control-modes.md), [v0.3 Lab Protocol Folder and Group Validation](../../../adrs/2026-12-24-v0-3-lab-protocol-folder.md)
- **Standards:** [text-style.md](../../../stds/text-style.md), [testing.md](../../../stds/testing.md)

## Contract

`markdown-dag` MUST validate all repository Markdown files (and walk `vibe/` directly so `--local` excluded docs are still checked, while excluding `vibe/tmp/` and `vibe/refs/pdfs/`):

- **Links and anchors:** Resolve relative links and `#anchor` slugs outside fenced code blocks, inline code, and HTML comments. Report broken links, missing anchors, path escapes, and unclosed code fences.
- **Shared DAG rules** (when `[dag].enforce = true`):
  - `README` -> `AGENTS`, `OTHER`.
  - `AGENTS` -> `PROCESS`, `RULES`, `TERMS`.
  - `PROCESS` -> `RULES`, `TERMS`, `STDS`; `RULES` -> `TERMS`, `STDS`.
  - Leaves (`TERMS`, `STDS`, `RFC_PROMOTED`, `RFC_REJECTED`) -> zero outbound links; `RFC_OPEN` -> zero canonical outbound links and zero inbound links from outside `rfcs/open/`.
  - `OTHER` -> `OTHER`, `README`, `AGENTS`.
  - Inbound links into `WORKS` from outside `vibe/works/` and cross-work-item links are forbidden.
- **`prod` DAG map:**
  - `SPEC_RELEASE` -> `SPEC_FEATURE`, `ADR`.
  - `SPEC_FEATURE` -> `SPEC_FEATURE`, `ADR`, `STDS`.
  - `ADR` -> older or same-day acyclic `ADR`, `RFC_PROMOTED`.
  - `WORKS` -> `SPEC_RELEASE`, `SPEC_FEATURE`, `ADR`, `STDS` (plus same work-item links).
- **`lab` DAG map:**
  - `WORKS` -> `PROTOCOL`, `ADR`, `LIT_SURVEY`, `LIT_PAPER`, `STDS` (plus same work-item links).
  - `PROTOCOL` (`vibe/docs/protocol/`) -> `PROTOCOL`, `ADR`, `LIT_SURVEY`, `LIT_PAPER`, `STDS`.
  - `ADR` -> older or same-day acyclic `ADR`, `LIT_SURVEY`, `LIT_PAPER`, `RFC_PROMOTED`.
  - `LIT_SURVEY` (`vibe/docs/lit/surveys/`) -> `LIT_SURVEY`, `LIT_PAPER`.
  - `LIT_PAPER` (`vibe/docs/lit/papers/`) -> leaf (zero outbound links; cite whitepapers via inline backtick citekeys matching `vibe/refs/sources.bib`).
  - `dag-refs-pdf-link`: forbid direct relative Markdown links into `vibe/refs/pdfs/`; reference PDFs by backtick citekey instead.
- **Cycle detection:** Run deterministic 3-color DFS across `.md` -> `.md` links and fail on any directed cycle.
- **Core budgets:** Enforce `[budgets]` line caps (`AGENTS.md`, `vibe/RULES.md`, `vibe/PROCESS.md`, `vibe/TERMS.md`) and `max_bytes`.
- **Doc hygiene:**
  - `vibe/docs/rfcs/`: forbid `- **Status:**` metadata lines.
  - `vibe/docs/adrs/`: require `## Decision`.
  - `vibe/docs/specs/features/` (`prod`): require `## Acceptance Criteria`.
  - `vibe/docs/protocol/` (`lab`): require `## Hypotheses & Kill Criteria` in at least one non-template Markdown file per protocol group (`vibe/docs/protocol` for root files and each `vibe/docs/protocol/<study>` subfolder), reporting `protocol-missing-section` on the missing group path.
  - `vibe/docs/lit/` (`lab`): require required paper/survey sections (`lit-missing-section`).
  - Skip link/hygiene checks on template files whose basename starts with `_` (still check unclosed fences).

## Acceptance Criteria

- Valid `prod` and `lab` Markdown DAG trees pass with exit `0`, including same-day acyclic ADR links and `--local` excluded `vibe/` docs.
- `vibe/refs/pdfs/` is excluded from `markdown-dag` scanning, and relative links targeting `vibe/refs/pdfs/` fail with `dag-refs-pdf-link` (exit `1`).
- Broken links, missing anchors, unclosed fences, forbidden upward/leaf/open-RFC/works links, directed cycles, budget overruns, RFC status lines, missing ADR `## Decision`, missing spec `## Acceptance Criteria`, `protocol-missing-section`, and `lit-missing-section` fail with exit `1`.
- Symlink/reparse, git, safety, or config errors return exit `2`.
