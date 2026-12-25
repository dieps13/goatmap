# Build Plan: Mountain Goat Docs Overhaul

- **Release Spec:** [v0.4 Release Spec](../../../map/specs/releases/v0-4.md)
- **Standards:** [text-style.md](../../../craft/text-style.md), [testing.md](../../../craft/testing.md), [commit.md](../../../craft/commit.md)

## Goal

Overhaul human-facing documentation around the Mountain Goat narrative using structural lessons from successful reference repos (`ponytail`, `caveman`, `spec-kit`, `superpowers`), without adding non-ASCII bytes, emojis, fake metrics, or Markdown DAG cycles.

## Affected Paths

- `README.md` (full redesign: hero, badges, quick jump nav, 4-column fact strip, story, cliff-vs-trail comparison, 30-second quickstart, trail anatomy + Mermaid 5-layer DAG, terrain matrix, catalog guide, agent skill install blocks, CLI reference, collapsible dev setup, FAQ)
- `catalog/README.md` (new browsable catalog index linking all 20 `craft/*.md` playbooks and 7 `checks/*.py` scripts with zero upward links)
- `goat/tracks/build/2026-12-25-mountain-goat-docs-overhaul/` (`plan.md` and `runs/2026-12-25_agent.md`)

## Verification

- All modified and added Markdown files use strict LF (`\n`), pure ASCII, and no UTF-8 BOM.
- `.venv\Scripts\ruff.exe check .`, `.venv\Scripts\pyright.exe`, `.venv\Scripts\tach.exe check`, `.venv\Scripts\pytest.exe -q`, `.venv\Scripts\gmap.exe status`, `.venv\Scripts\gmap.exe status --all`, and `.venv\Scripts\gmap.exe check` exit `0`.
