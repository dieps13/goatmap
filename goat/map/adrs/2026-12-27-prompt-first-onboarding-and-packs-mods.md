# ADR: Prompt-First Agent Onboarding and Packs-as-Mods

- **Status:** Accepted
- **Date:** 2026-12-27
- **Related:** [v2 Markdown Context OS](2026-12-24-v2-markdown-context-os-and-minimal-cli.md), [Goat Scout Prototype (v1)](2026-12-26-goat-scout-prototype.md)
- **Promoted RFC:** [Prompt-First Agent Onboarding and Packs-as-Mods](../rfcs/promoted/2026-12-26-prompt-first-onboarding-and-packs-mods.md)

## Context

New users often prefer handing a short setup prompt to their AI agent rather than reading every profile, control mode, and opt-in pack entry manually. At the same time, adding a third skill dedicated to onboarding interviews would duplicate roughly 80% of `skills/goatmap/` Bootstrap Workflow, blur routing between skills, and still fail to help users who paste a GitHub URL without installing a plugin.

## Decision

1. Keep the plugin strictly at two skills (`skills/goatmap/` and `skills/goat-scout/`) and do not add a third onboarding skill.
2. Add an on-demand reference `skills/goatmap/references/setup-interview.md` (linked one-hop from `skills/goatmap/SKILL.md`) covering read-only greenfield/brownfield triage, up to 3-4 short setup questions, decision mapping to `baa init` flags and `packs/`, non-destructive pack installation, and Gate 1 approval.
3. Add copy-paste onboarding prompts to `README.md` (greenfield, brownfield via `goat-scout`, and selective Packs-as-Mods) and `packs/README.md`, with every prompt ending at `baa init` / `baa check` and requiring Gate 1 approval before mutating files.
4. Keep `baa` (`init`, `status`, `check`) as the sole deterministic enforcement engine, with zero changes to `src/goatmap/` or `goat/config.toml`.

## Consequences

- Both installed-plugin users and zero-install GitHub-URL users get interactive onboarding without weakening CLI determinism or adding skill metadata bloat.
- `README.md` links currently point to `main` because `skills/goat-scout/` and `setup-interview.md` postdate tag `v0.5.0`; release docs should swap in pinned release tags once tagged.
- `tests/unit/test_plugin_skill.py` guards `setup-interview.md` invariants and prompt-first `README.md` / `packs/README.md` coverage.
