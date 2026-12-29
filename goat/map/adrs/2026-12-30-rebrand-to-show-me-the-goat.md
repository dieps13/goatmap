# ADR: Rebrand External Plugin and Repository to Show Me The Goat

- **Status:** Accepted
- **Date:** 2026-12-30
- **Related:** [Pure Plugin-First Distribution and Composable Capabilities Config](2026-12-30-pure-plugin-and-capabilities-config.md)

## Context

The GitHub repository was renamed from `dieps13/goatmap` to `dieps13/show-me-the-goat` because single-word `goatmap` felt cramped visually after dropping PyPI distribution, and the new name captures the core verification promise ("Talk is cheap. Show me the goat -- show me the decision, contract, trail, and receipt.").

## Decision

1. **Rebrand external distribution surfaces to `show-me-the-goat` (`Show Me The Goat`):**
   - Update plugin manifests (`.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`, `.codex-plugin/plugin.json`, `.cursor-plugin/plugin.json`, `gemini-extension.json`), `action.yml`, `skills/goat-trail/`, `skills/goat-scout/SKILL.md`, `packs/README.md`, templates, `AGENTS.md`, `goat/TRAIL.md`, `goat/LEGEND.md`, `CHANGELOG.md`, and `README.md`.
   - Rewrite the `README.md` hero and story to bridge Linus Torvalds' "Talk is cheap. Show me the code." to the AI-agent era while explicitly clarifying the mountain-goat trail metaphor (not the sports acronym).
2. **Keep internal identifiers stable (no gratuitous churn):**
   - Keep `src/goatmap/`, governance folder `goat/`, launcher `skills/goat-trail/scripts/baa.py`, skill names `goat-trail` and `goat-scout`, and version `0.7.0` unchanged.
   - Preserve zero changes to protected files (`pyproject.toml`, `tach.toml`, `goat/config.toml`, `goat/LAWS.md`, `.githooks/*`).

## Consequences

- Users install from `dieps13/show-me-the-goat` and reference `uses: dieps13/show-me-the-goat@v0.7.0` in GitHub Actions CI.
- Existing `dieps13/goatmap` URLs redirect on GitHub, and internal Python/governance code remains untouched and fully compatible.
