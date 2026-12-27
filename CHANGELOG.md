# Changelog

All notable changes to Goatmap (`goatmap`) are documented in this file.

The format follows Keep a Changelog and Semantic Versioning. Note: the pre-v2 tag `v0.5-legacy` belongs to the archived Vibe prototype prior to the GoatMap v2 architecture.

## [0.6.0] - 2026-12-27

### Added

- Zero-dependency `skills/goat-scout/` v1 prototype (`SKILL.md`, `scout.py`, `viewer.html`) with offline animated mountain-goat tour, module dependency and cycle graph, blast-radius analysis, heuristic `tested_by` links, 1-hop diff risk, read-only Markdown pre-flight checks, and unit tests.
- On-demand `skills/goat-trail/references/setup-interview.md` and prompt-first copy-paste onboarding blocks in `README.md` and `packs/README.md`.
- Release and versioning checklist in `goat/craft/release.md`.

### Changed

- Breaking: renamed operational skill directory and frontmatter name from `skills/goatmap/` (`name: goatmap`) to `skills/goat-trail/` (`name: goat-trail`) to pair symmetrically with `skills/goat-scout/` while preserving the `goatmap` PyPI package, plugin name, and `baa` CLI.

## [0.5.0] - 2026-12-26

### Added

- GitHub Actions Trusted Publishing (OIDC) workflow `.github/workflows/publish.yml` with release tag/version validation, full verification gates, `python -m build`, `twine check --strict`, and clean-wheel smoke testing.

### Changed

- Breaking: renamed CLI entrypoint from `gmap` to `baa` and unified repo, package, and skill branding to `goatmap` (`Goatmap`).
- Moved mascot and logo assets to `.github/assets/` and renamed `catalog/` to `packs/`.
- Updated `README.md` with absolute GitHub image/file URLs and `pip install goatmap` for PyPI rendering.
- Removed dead helpers, shared `elapsed_ms` across `core`, `gates`, and `cli`, and marked `.tmpl` assets `linguist-detectable=false`.

### Fixed

- Resolved `src/` audit findings 1-7 with regression tests.

## [0.4.1] - 2026-12-25

### Added

- Release spec `goat/map/specs/releases/v0-4.md` documenting `0.4.0` scope and acceptance criteria (and trimmed v0.4 ADR links from `v0-3.md`).
- Browsable `catalog/README.md` index linking all 20 `catalog/craft/` playbooks and 7 `catalog/checks/` scripts with zero upward links.
- Real dogfooded `goat/tracks/build/` records with strict LF `Plan-SHA` hashes (`2026-12-25-remove-vitepress-website`, `2026-12-25-v0-4-release-spec`, and `2026-12-25-mountain-goat-docs-overhaul`).

### Changed

- Overhauled `README.md` around the Mountain Goat narrative (centered mascot hero, badges, quick jump nav, 4-column fact strip, cliff-vs-trail comparison, 30-second quickstart, Mermaid 5-layer DAG, terrain matrix, agent skill install blocks, and FAQ).
- Relocated `mascot.jpg` and `logo.svg` from `website/public/` to `assets/`.

### Removed

- Unhosted VitePress `website/` directory and Node.js `docs` CI job to keep the main repository focused on Python, Markdown governance, and skills.

### Fixed

- Made `os.lstat` monkeypatches POSIX-safe in `tests/unit/test_fs.py` and `tests/unit/test_map.py` for Linux CI.
- Anchored root `.gitignore` (`build/` -> `/build/`) so `goat/tracks/build/` is no longer silently gitignored.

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
