# RFC: Plug-In & Adapt Mode (Non-Invasive Repository Integration)

- **Date:** 2026-12-20
- **TL;DR:** Position Vibe as a non-invasive adapter harness that adapts to a user repository's existing layout via `vibe.toml` path mappings instead of imposing Vibe's `docs/` folder hierarchy.

## Problem / Trigger

In v0.1, `vibe init` defaults to scaffolding `RULES.md` and `docs/{decisions,specs,rfcs}/`, and `doc-check` assumes those fixed paths. Attaching Vibe to an existing repository that already has its own documentation layout creates unwanted file noise and friction around Vibe's identity as an attachable context-management layer.

## Options & Trade-offs

- **Option A (Recommended for v0.1.1 / v0.2):** Default `vibe init` scaffolds only Vibe's own non-invasive footprint (`.vibe/`, `vibe.toml`, and the managed `<!-- vibe:start -->`...`<!-- vibe:end -->` block in `AGENTS.md` with embedded Harness Flow). Add optional `[paths]` mapping in `vibe.toml` for router files and ADR/spec/RFC directories (absent paths are skipped cleanly by `doc-check`), and move `docs/{decisions,specs,rfcs}/` scaffolding behind an opt-in flag (for example, `--with-docs`).
- **Option B:** Keep full `docs/` scaffolding as the default and only add `[paths]` overrides in `vibe.toml`. Smaller migration, but remains noisy when onboarding existing repositories.

Trade-off: Option A requires a small config schema addition and updates to `init` / `doc-check` specs, while sharply reducing intrusiveness for existing projects.

## Promotion Criteria

- Complete v0.1 Slices 3-6 and dogfood `vibe init` and `vibe check` on at least one independent pre-existing Python repository.
- Confirm whether `[paths]` overrides plus `--with-docs` cover real-world repository layouts cleanly.
- Move this RFC to `docs/rfcs/promoted/` and publish a formal ADR plus updated `cli-contract.md` and `doc-check.md` specs.
