# ADR: Rename Operational Skill to goat-trail

- **Status:** Accepted
- **Date:** 2026-12-27
- **Related:** [Goat Scout Prototype (v1)](2026-12-26-goat-scout-prototype.md), [Prompt-First Onboarding and Packs-as-Mods](2026-12-27-prompt-first-onboarding-and-packs-mods.md)

## Context

With the addition of `skills/goat-scout/` for brownfield reconnaissance and interactive offline tours, keeping the daily operational skill named `skills/goatmap/` (`name: goatmap`) collides with the broader package/plugin name and obscures the two-step workflow between scouting and daily operation.

## Decision

1. Rename the operational skill directory and frontmatter name from `skills/goatmap/` (`name: goatmap`) to `skills/goat-trail/` (`name: goat-trail`) to pair symmetrically with `skills/goat-scout/`.
2. Keep the PyPI package, plugin manifests, marketplace entry, repository URL, and brand name unchanged as `goatmap` (`pip install goatmap`, `/plugin install goatmap@goatmap`, `baa` CLI).
3. Bump the package and plugin version to `0.6.0` (breaking skill name change under `0.x`) and update active specs, `goat/craft/release.md`, `README.md`, `CHANGELOG.md`, and tests in the same batch. Leave append-only historical records (prior ADRs, promoted RFCs, `v0-4.md`, closed tracks) untouched.

## Consequences

- Agents and users see a clear two-skill pair shared via `./skills/`: `goat-scout` (recon/tour) and `goat-trail` (bootstrap, setup interview, daily `baa` workflow).
- External callers referencing `skills/goatmap/SKILL.md` or skill name `goatmap` must migrate to `skills/goat-trail/SKILL.md` and `goat-trail` on `0.6.0`.
- `pyproject.toml` changes from `0.5.0` to `0.6.0` (protected file diff approved for this release batch).
