# Build Plan: Rebrand External Surfaces to Show Me The Goat

- **Branch:** `chore/rebrand-show-me-the-goat`
- **ADR:** [Rebrand External Plugin and Repository to Show Me The Goat](../../../map/adrs/2026-12-30-rebrand-to-show-me-the-goat.md)
- **Protected files:** None

## Goal

Sync all external repository URLs, plugin manifests, GitHub Action metadata, skill docs, templates, and README narrative to **Show Me The Goat** (`dieps13/show-me-the-goat`) while keeping version `0.7.0` and internal `src/goatmap/`/`goat/`/`baa`/`goat-trail`/`goat-scout` identifiers intact.

## Scope

1. Update 5 plugin manifests (`.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`, `.codex-plugin/plugin.json`, `.cursor-plugin/plugin.json`, `gemini-extension.json`) and `action.yml`.
2. Update `skills/goat-trail/`, `skills/goat-scout/SKILL.md`, `packs/README.md`, `src/goatmap/assets/templates/{README,lab_README}.md.tmpl`, `AGENTS.md`, `goat/TRAIL.md`, `goat/LEGEND.md`, and `CHANGELOG.md`.
3. Rewrite `README.md` hero, story, and links for `Show Me The Goat` (`dieps13/show-me-the-goat`).
4. Update `tests/unit/test_plugin_skill.py` to enforce the new plugin name and repo URLs across manifests and docs.

## Verification

- `.venv\Scripts\ruff.exe check .`
- `.venv\Scripts\pyright.exe`
- `.venv\Scripts\tach.exe check`
- `.venv\Scripts\pytest.exe -q`
- `.venv\Scripts\python.exe skills/goat-trail/scripts/baa.py status`
- `.venv\Scripts\python.exe skills/goat-trail/scripts/baa.py check`
