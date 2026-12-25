# Changelog

All notable changes to GoatMap (`goat-map`) are documented in this file.

The format follows Keep a Changelog and Semantic Versioning. Note: the pre-v2 tag `v0.5-legacy` belongs to the archived Vibe prototype prior to the GoatMap v2 architecture.

## [0.4.0] - 2026-12-25

### Added

- Mountain Goat mascot (`website/public/mascot.jpg`) and minimalist goat-head SVG favicon (`website/public/logo.svg`).
- Root `literature/` archive layout for the `lab` profile (`sources.bib`, gitignored `archive/` with readable `YYYY_FirstAuthor_ShortTitle.pdf` naming, tracked `findings/` leaf notes with `- **Archive:**` metadata, and `surveys/`).
- Expanded `catalog/craft/` bootstrap library to 20 pure-ASCII zero-link playbooks (including `text-style.md`, `naming.md`, `debugging.md`, `env-and-config.md`, `survey.md`, `data-hygiene.md`, `academic-writing.md`, and `stats-and-eval.md`).
- Expanded `catalog/checks/` stdlib check library to 7 scripts (added `no_emoji_ascii.py`, `no_local_paths.py`, and `archive_naming.py`).
- Single-source agent skill pack `skills/goat-map/` (`SKILL.md`, `references/commands.md`, `references/catalog-menu.md`) with thin plugin manifests for Claude Code, Codex, Cursor, OpenCode, and Gemini CLI / Antigravity.
- MIT `LICENSE`, package metadata in `pyproject.toml`, and GitHub Actions CI workflow (`.github/workflows/ci.yml`).

### Changed

- Rebranded distribution, CLI, package, and governance root from Vibe to GoatMap (`goat-map`, `gmap`, `src/goatmap/`, `goat/`).
- Adopted the Mountain Goat governance layout inside `goat/` (`LAWS.md`, `TRAIL.md`, `LEGEND.md`, `craft/`, `map/`, `tracks/`, `gear/`, `camp/`) and promoted `goat/map/stds/` to `goat/craft/` (and `catalog/stds/` to `catalog/craft/`).
- Shortened core identifiers to `GOAT_ALLOW_PROTECTED=1`, `<!-- goat:start -->` / `<!-- goat:end -->`, and `<<<GOAT_MAP:{nonce}>>>`.
- Renamed core checks to `markdown-dag`, `camp-guard`, `safety`, `protected-files`, and `gear-checks`.
- Updated VitePress sidebar labels from `Standards & Checks Catalog` to `Craft & Checks Catalog` and aligned docs to `0.4.0`.
