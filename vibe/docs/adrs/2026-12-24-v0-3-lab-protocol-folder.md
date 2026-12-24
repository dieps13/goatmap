# ADR: v0.3 Lab Protocol Folder and Group Validation

- **Status:** Accepted
- **Date:** 2026-12-24
- **Supersedes:** [v0.3 Profiles and Control Modes](2026-12-24-v0-3-profiles-and-control-modes.md) (renames `vibe/docs/design/` to `vibe/docs/protocol/` and replaces per-file section checks with directory-group checks)

## Context

In the initial `0.3.0` layout, `lab` repositories placed experimental plans under `vibe/docs/design/` and `markdown-dag` required every file in that directory to include `## Hypotheses & Kill Criteria`.

The name `design/` blurs with software or UI design, whereas research workflows commonly split a study protocol into focused full-name files (`problem-statement.md`, `research-questions.md`, `hypotheses.md`, `methodology.md`) rather than cramming every section into a single file. In addition, the `lab` DAG table in `markdown_dag.py` omitted two acyclic edges documented in the feature spec (`PROTOCOL -> LIT_PAPER` and `LIT_SURVEY -> LIT_SURVEY`).

## Decision

1. **Rename `vibe/docs/design/` to `vibe/docs/protocol/`:**
   - Replace the `DESIGN` DAG category with `PROTOCOL` and rename the rule `design-missing-section` to `protocol-missing-section`.
   - Keep `vibe/docs/protocol/` distinct from `vibe/docs/rfcs/` (unapproved ideas) and `vibe/works/lab/` (individual experiment runs).
2. **Validate `## Hypotheses & Kill Criteria` per protocol group:**
   - Files directly under `vibe/docs/protocol/` form one group (`vibe/docs/protocol`).
   - Each top-level study subfolder (`vibe/docs/protocol/<study>/`) forms its own independent group (`vibe/docs/protocol/<study>`).
   - Skip template files whose basename starts with `_`.
   - Pass when at least one non-template Markdown file in the group contains `## Hypotheses & Kill Criteria`, supporting both single-file protocols and modular full-name files (`problem-statement.md`, `research-questions.md`, `hypotheses.md`, `methodology.md`).
3. **Align `lab` DAG edges with the spec:**
   - Allow `PROTOCOL -> LIT_PAPER` and `LIT_SURVEY -> LIT_SURVEY` (still acyclic under 3-color DFS).
   - Keep all other `lab` DAG invariants unchanged, including `LIT_PAPER` as a zero-link leaf and `dag-refs-pdf-link`.

## Consequences

- `lab` repositories can organize protocols either as one file or as modular full-name files without tripping false-positive section errors.
- Multi-study repositories still fail closed if any individual study subfolder omits `## Hypotheses & Kill Criteria`.
- `markdown-dag` matches the `markdown-dag.md` specification on `PROTOCOL -> LIT_PAPER` and `LIT_SURVEY -> LIT_SURVEY`.
- Earlier append-only records (`2026-12-24-v0-3-profiles-and-control-modes.md` and promoted RFCs) stay untouched for audit history.
