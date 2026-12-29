# ADR: Rename Internal Engine Package to `src/baa/`

- **Status:** Accepted
- **Date:** 2026-12-30
- **Related:** [Rebrand External Plugin and Repository to Show Me The Goat](2026-12-30-rebrand-to-show-me-the-goat.md)

## Context

Following the external rebrand to `show-me-the-goat` and removal of Python package distribution, `src/goatmap/` remained the last active code path using the retired `goatmap` name. Every module inside `src/goatmap/` serves the `baa` engine exclusively (`goat-scout` and `packs/checks/` are standalone stdlib scripts).

## Decision

1. Move `src/goatmap/` to `src/baa/` using `git mv` while keeping a single namespaced Python package under `src/` (`baa.core`, `baa.assets`, `baa.gates`, `baa.cli`) to avoid global `sys.path` collisions with generic top-level names like `core` or `cli`.
2. Rename `GoatMapConfig` -> `BaaConfig`, `GoatMapError` -> `BaaError`, and `_GoatMapArgumentParser` -> `_BaaArgumentParser`, and update `skills/goat-trail/scripts/baa.py`, `tach.toml`, `goat/LAWS.md`, `goat/gear/`, `AGENTS.md`, `README.md`, `goat/craft/release.md`, core feature specs, and tests accordingly.
3. Clean up remaining `Goatmap` brand labels in `src/baa/assets/templates/LEGEND.md.tmpl`, `src/baa/cli/init_cmd.py`, and core feature specs.
4. Keep version `0.7.0`, `tach.toml` one-way module boundaries, and external plugin/Action surfaces unchanged.

## Consequences

- Active code, tests, `tach.toml`, and `skills/goat-trail/scripts/baa.py` share one consistent `baa` engine namespace with zero `goatmap` imports left.
- `skills/goat-trail/scripts/baa.py` inserts `src/` at `sys.path[0]` before importing `baa.cli`, so it never self-shadows `scripts/baa.py` and still exits `2` with `[ERR]` and `fix:` when `src/baa/` is absent.
- Historical append-only ADRs, RFCs, tracks, release specs, and earlier `CHANGELOG.md` entries keep their original wording.
