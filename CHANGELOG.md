# Changelog

All notable changes to Show Me The Goat (formerly Goatmap) are documented in this file.

The format follows Keep a Changelog and Semantic Versioning.

## [Unreleased]

## [0.9.0] - 2026-12-31

### Added

- Optional `[tracks].require_owns = true` config flag (default `false`) enforcing `Owns:` declarations (`track-missing-owns`, exit `1`) in `tracks-health` and `baa status`, plus diff-vs-`Owns:` enforcement (`track-owns-violation`, exit `1`, honoring `--base`/`GOAT_BASE_REF`) in `tracks-health` across `--fast` and full checks.
- Automatic `--record` actor fallback to slugified ASCII `git config user.name` when `--actor` and `GOAT_ACTOR` are unset (falling back cleanly to `"agent"` when empty or non-ASCII-only).
- Optional `Owns:` header on `plan.md`, `issue.md`, and `topic.md` with `find_ownership_overlaps()` and `track-ownership-overlap` enforcement in `tracks-health` and `baa status`, including `/**/` and leading `**/` glob support.
- `baa check --base <ref>` (and `GOAT_BASE_REF` environment equivalent) using `git merge-base <base> HEAD` for PR diff checks in `protected-files`, `tracks-health`, and `gear-checks`, plus `action.yml` optional `base` input auto-detecting `origin/<base>` on `pull_request` and `merge_group` events (failing closed with exit `2` if missing, e.g. shallow checkout without `fetch-depth: 0`).
- `GOAT_ACTOR` default for `baa check --record --actor` and OS-level exclusive receipt creation via `atomic_create_new_text()` (`O_CREAT | O_EXCL`).
- Linked `git worktree` visibility (`list_worktrees()`, including `current`, `locked`, and `prunable` flags) in `baa status`, plus `<main-repo>/.venv/{Scripts,bin}` fallback (including relative `.venv/{Scripts,bin}/...` commands and `.githooks/pre-commit`) in `resolve_executable()` and `VIRTUAL_ENV`/`PATH` propagation in `external_commands.py`.
- Opt-in `[git].commit_check = "ancestor" | "tracked"` (default `"ancestor"`) for squash/rebase merge workflows, plus clean shallow-clone receipt handling.
- `pull_request`-only `Run baa PR diff checks` step in `.github/workflows/ci.yml` (`shell: bash`, label-gated `allow-protected`) checking `protected-files`, `tracks-health`, and `gear-checks`, plus `fetch-depth: 0` checkout.

### Changed

- Broadened marketplace plugin description to AI agents and removed obsolete PyPI and legacy tag notes from docs and `CHANGELOG.md`.
- Updated `packs/checks/work_item_guard.py` (and self-hosted `goat/gear/04_work_item_guard.py`) to honor `GOAT_BASE_REF`, `[git].commit_check`, `/**/` and leading `**/` globs, scope `Owns:` checks to `touched_tracks` when present (so untouched teammates' tracks cannot widen or bypass scope), and enforce `Owns:` on 1-2 file `src/`/`skills/` edits when governed.
- Updated `packs/checks/floor_guard.py` to support `GOAT_BASE_REF` merge-base PR diffing.
- Synced `goat/craft/swarm.md`, `packs/craft/swarm.md`, `goat/TRAIL.md`, `TRAIL.md.tmpl`, `lab_TRAIL.md.tmpl`, `goat_config.toml.tmpl`, `README.md`, `skills/goat-trail/` (including a `Team / multi-agent repo` matrix row in `setup-interview.md` and dirty/active-track branch/worktree boot guidance), and core specs with `Owns:`, `require_owns`, `track-owns-violation`, shared `git stash` bans, worker boundaries, coordinator conflict/rebase rules, `GOAT_ACTOR`, `--base`/`GOAT_BASE_REF`, and `fetch-depth: 0` CI setup.

### Fixed

- Disabled optional Git index locks (`GIT_OPTIONAL_LOCKS=0`) across `run_git()`, `map.py`, `scout.py`, `action.yml`, `goat/gear/`, and `packs/checks/` to avoid `.git/index.lock` contention during concurrent runs.
- Normalized `\r\n` and `\r` to `\n` before hashing in `read_text_and_sha256(..., normalize_eol=True)` so Windows CRLF and POSIX LF checkouts compute identical `Plan-SHA` digests.
- Used microsecond receipt timestamps (`%Y-%m-%d_%H%M%S_%f`) and zero-padded collision suffixes (`_0001`) so `latest_run` orders chronologically across actors and `> 9` collisions.
- Tolerated concurrent `FileNotFoundError` (and transient Windows `WinError 5` delete-pending retries in `camp-guard`) and skipped atomic `.*.tmp` files across `camp-guard`, `map.py`, `safety_scan.py`, and `markdown_dag.py` while failing closed on permission and encoding errors.
- Flagged case-colliding item IDs inside the same track as `ERROR` to protect Windows/macOS checkouts.
- Set `shell: bash` for the `Run baa PR diff checks` step in `.github/workflows/ci.yml` on Windows runners.

## [0.8.1] - 2026-12-30

### Changed

- Made `version` optional in `load_config` and omitted `version = 2` from newly generated `goat/config.toml` files and this repository's `goat/config.toml` (defaults to `2`; existing `version = 2` configs stay valid while invalid values still fail).
- Refined the `README.md` opening story to unify Proof and Guidance ("Yesterday's proof is tomorrow's map"), moved Quickstart directly after the story, collapsed the 5-layer Mermaid DAG, and streamlined `Under the Hood`.
- Removed `.githooks/* linguist-detectable=false` from `.gitattributes` so GitHub Linguist detects Shell in `.githooks/pre-commit`.

### Fixed

- Updated the Antigravity CLI install command in `README.md` to use a cloned local directory (`git clone --depth 1` plus `agy plugin install ./show-me-the-goat`) and replaced prose double dashes in `README.md` with standard ASCII punctuation.

## [0.8.0] - 2026-12-30

### Why This Shift

- Renamed external repository, plugin name, marketplace entry, Action display name, and public docs from `goatmap` (`dieps13/goatmap`) to `show-me-the-goat` (`dieps13/show-me-the-goat`, **Show Me The Goat**). Internal governance layout `goat/`, launcher `skills/goat-trail/scripts/baa.py`, and skill names `goat-trail`/`goat-scout` remain unchanged.
- Real dogfooding pushed Show Me The Goat from standalone CLI to CLI + skills, and now to Skills-First with zero Python packaging. The core guarantees remain unchanged: budgeted context, one-way Markdown DAG, dated ADRs, and deterministic verification via `skills/goat-trail/scripts/baa.py` and `action.yml`.

### Removed

- Python package build layer (`[build-system]`, `[project]`, `[project.scripts]`, `hatchling`) and manual `uvx`/`pip install git+...` onboarding instructions.
- `baa init --hooks`, `src/goatmap/assets/templates/githooks_pre-commit.tmpl`, and `src/goatmap/assets/templates/lab_config.toml.tmpl`.
- `--profile` (`prod`/`lab`/`rnd`) and dead root labels (`profile`, `mode`, `reviewer`) from `goat/config.toml`.

### Changed

- Renamed internal Python engine package from `src/goatmap/` to `src/baa/` (`BaaConfig`, `BaaError`, keeping `tach.toml` one-way boundaries unchanged) and cleaned up remaining `Goatmap` labels in active templates, core specs, and `goat/craft/release.md`.
- Routed local development, internal CI, `.githooks/pre-commit`, agent skills, and `action.yml` through one entry point: `skills/goat-trail/scripts/baa.py`.
- Made composable `[capabilities]` (`specs`, `briefs`, `literature`) and `--with <caps|none>` the sole domain model, emitting minimal runtime-effective `goat/config.toml` files (keeping `--mode` and `--reviewer` as init-time rendering options only).
- Rewrote `README.md` to Skills-First onboarding (install plugin, talk to agent, optional GitHub Action) and expanded `goat/gear/02_zero_runtime_deps.py` to enforce no build layer and stdlib-only imports under `src/baa/` and `skills/`.
- Added explicit migration error guidance when `goat/config.toml` contains removed legacy keys (`profile`, `mode`, `reviewer`).

### Fixed

- Fixed `skills/goat-trail/scripts/baa.py` self-shadowing when `src/` appears after `scripts/` on `sys.path`, and updated `.gitattributes` Linguist path to `src/baa/assets/templates/*.tmpl`.

### Migration (from 0.6.x / 0.7.0)

- Install Show Me The Goat as an agent plugin (`agy plugin install`, Claude Code `/plugin`, or Gemini CLI extension) instead of installing a Python package; no PyPI or manual CLI install is needed.
- Remove `profile`, `mode`, and `reviewer` from `goat/config.toml` and declare `[capabilities]` explicitly (`prod` -> `specs = true`; `lab` -> `briefs = true, literature = true`; `rnd` -> all three `true`).
- Run deterministic checks through your agent (`skills/goat-trail/scripts/baa.py`) or in CI via `uses: dieps13/show-me-the-goat@v0.8.0` (or `@main` for unreleased changes).

## [0.7.0] - 2026-12-29

### Added

- Zero-dependency plugin launcher `skills/goat-trail/scripts/baa.py` resolving bundled `../../../src/goatmap/` (or installed `goatmap`), exiting `2` when neither is available.
- Root composite GitHub Action `action.yml` running `skills/goat-trail/scripts/baa.py` for `check` and `status` in downstream CI without PyPI or `pip install`.
- Opt-in `--hooks` flag for `baa init` to scaffold `.githooks/pre-commit`, configure `core.hooksPath`, and include `.githooks/*` in `[protected].files`.
- `baa check --record <track>/<id>` (plus `--actor <name>`) writing append-only machine-verified run receipts under `runs/` (full check only; sets `Commit: <HEAD>` only when pass and `dirty == 0`).
- Git ancestry verification (`git merge-base --is-ancestor <sha> HEAD`) in `core/tracks.py` on non-shallow repositories.

### Changed

- Moved `skills/goat-scout/scout.py` to `skills/goat-scout/scripts/scout.py` to align both skills with the standard `SKILL.md` + `scripts/` + `references/` layout.
- Made `.githooks/pre-commit` opt-in on `baa init` and silenced `hooks-not-configured` in `baa status` when `.githooks/pre-commit` is absent.
- Updated `skills/goat-trail/`, `skills/goat-scout/SKILL.md`, `README.md`, `cli-contract.md`, `goat-scout.md`, and `goat/craft/release.md` for plugin-first GitHub distribution.
- Documented the "Leave a Trail" philosophy and trail recording rules across `README.md`, `goat/TRAIL.md`, `goat/LEGEND.md`, ADR templates, `skills/goat-trail/`, and synced core feature specs.
- Expanded `goat/gear/03_cli_docs_and_hooks.py` to scan all non-template core specs plus `skills/goat-trail/SKILL.md` and `skills/goat-trail/references/commands.md`.

### Removed

- Retired `.github/workflows/publish.yml` (PyPI publishing); GitHub tags and releases are now the single source of truth while `pyproject.toml` stays for dev tooling and optional `git+` installs.

## [0.6.0] - 2026-12-29

### Added

- Headless zero-dependency `skills/goat-scout/` (`SKILL.md`, `scout.py`) with Markdown briefing (`brief.md`, `--stdout`), module dependency and cycle graph, blast-radius queries (`--impact`), heuristic `tested_by` links, 1-hop working-tree diff risk (`--diff`), and read-only Markdown pre-flight checks.
- Control-plane hardening gates: `tracks-health` (fails on `STALE`/`ERROR` items in `goat/tracks/`) and opt-in `branch-guard` (`[git]` config, `--protect-main`, `--protect-after-tag`, `--allow-main`, `GOAT_ALLOW_MAIN=1`), bringing core checks to 7.
- Pack check `packs/checks/work_item_guard.py` (self-hosted as `goat/gear/04_work_item_guard.py`).
- Composable `[capabilities]` (`specs`, `briefs`, `literature`) in `goat/config.toml`, `--profile rnd` preset, `--with <caps>` CLI flag, and `capabilities` reporting in `baa status` (text and JSON).
- Pack check `packs/checks/no_emoji.py` (blocks emojis while allowing localized UTF-8 prose and math symbols), bringing pack checks to 9.
- Cross-track `Depends-On` support allowing plan tracks to depend on log tracks (`survey`/`debug`), plus default `goat/tracks/debug` scaffolding across all presets.
- Quarantined brainstorm discussion folder `goat/map/rfcs/threads/` enforced by `markdown-dag` (`dag-rfc-thread-link`).
- On-demand `skills/goat-trail/references/setup-interview.md` and prompt-first copy-paste onboarding blocks in `README.md` and `packs/README.md`.
- Release and versioning checklist in `goat/craft/release.md`.

### Changed

- Breaking: renamed operational skill directory and frontmatter name from `skills/goatmap/` (`name: goatmap`) to `skills/goat-trail/` (`name: goat-trail`) to pair symmetrically with `skills/goat-scout/` while preserving the `goatmap` PyPI package, plugin name, and `baa` CLI.
- Breaking: renamed log-track step folders from `notes/` to `steps/` across `core/tracks.py`, templates, `packs/checks/work_item_guard.py`, `goat/gear/04_work_item_guard.py`, docs, and existing tracks.
- Upgraded `packs/checks/archive_naming.py` to support optional topic subfolders (`[topic/]YYYY_FirstAuthor_ShortTitle.pdf`) and `packs/checks/one_way_src_boundary.py` to cover `experiments`, `labs`, `scripts`, and `notebooks`.
- Dropped default `literature/surveys/_template.md` scaffolding (use `goat/tracks/survey/` for active literature synthesis) and added `agents-budget-exceeded` warning when appending to an oversized existing `AGENTS.md`.
- Exposed `GitConfig`, `list_matching_tags`, `run_branch_guard`, and `run_tracks_health` in `tach.toml`, reusing `list_matching_tags` in `branch_guard.py`.
- Shared `run_subprocess_tree` helper between `external_commands.py` and `gear_checks.py`, and simplified `.githooks/pre-commit` (and its template) to delegate env overrides directly to `baa check --fast`.

### Fixed

- Preserved customized fenced `AGENTS.md` content during `baa init` unless `--force` is passed (still validates fence markers unconditionally).
- Enforced on-disk filename casing in `markdown-dag` so Windows case-mismatched links cannot bypass quarantine or DAG rules.
- Checked `cwd/.venv/{Scripts,bin}` and Windows `Scripts/` inside `resolve_executable` while refusing symlinked `.venv` and bare CWD decoys.
- Rejected unknown/typo keys in `goat/config.toml` across root and all sections.
- Required hex commit SHAs (`7..40` chars) before checking commit existence and derived `BLOCKED` against post-`ERROR` track states in `core/tracks.py`.
- Kept full module file lists in `goat-scout` `survey.json` for `--impact`, tracked `configFiles` for blueprint protection hints, resolved `repo_root` in `_default_output_dir`, and hardened `_check_preflight` (`unquote`, containment, `goat/literature/archive/`).
- Scanned untracked code files and caught `TimeoutExpired` in `packs/checks/floor_guard.py`, aligned `work_item_guard.py` (and `04_work_item_guard.py`) closing rules with `core/tracks.py` and `utf-8-sig`, and made `packs/checks/no_local_paths.py` binary/non-UTF-8 safe.
- Added `GIT_TERMINAL_PROMPT=0` and removed redundant `CAMP_DIR_REL_PATH` filter in `core/map.py`.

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
