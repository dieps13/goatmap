# ADR: Rename CLI Entrypoint to baa

- **Date:** 2026-12-26
- **Related:** [Rebrand Vibe to GoatMap](2026-12-25-rebrand-to-goat-map.md)

## Context

`gmap` reads like an abbreviation for Google Maps, while `goat` collides on `PATH` with Bluesky's CLI (`bluesky-social/goat`) and Bioconda's Genomes on a Tree package, and `gm` collides with GraphicsMagick.

## Decision

Rename the GoatMap CLI entrypoint from `gmap` to `baa` (`baa init`, `baa status`, `baa check`) across `pyproject.toml`, `src/goatmap/`, packaged templates, `.githooks/pre-commit`, `.github/workflows/ci.yml`, `goat/gear/03_cli_docs_and_hooks.py`, `skills/goat-map/`, plugin manifests, active docs/specs, and tests.

Keep distribution and internal identifiers unchanged: `GoatMap`, `goat-map`, `src/goatmap/`, `goat/`, `GOAT_ALLOW_PROTECTED=1`, `<!-- goat:start -->` / `<!-- goat:end -->`, and `<<<GOAT_MAP:{nonce}>>>`. Leave append-only historical records (`CHANGELOG.md`, prior dated ADRs, and closed `2026-12-25` tracks) untouched.

## Consequences

- `baa` is 3 characters, matches the mountain-goat theme, and avoids known Homebrew/PyPI/Cargo/Bioconda binary collisions.
- This is a breaking CLI entrypoint rename for users and hooks invoking `gmap`; reinstall with `pip install -e .` (or from GitHub) to replace `gmap` with `baa`.
