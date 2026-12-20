# RFCs & Ideas (Non-Normative)

> Do **not** preload this directory at session start. Nothing here is approved for
> implementation until promoted to `docs/decisions/` or `docs/specs/`.

## Lifecycle Folders (Status = Directory)

- `open/` — Active ideas or design proposals under discussion.
- `parked/` — Deferred proposals kept for a later release.
- `promoted/` — Accepted proposals moved into formal ADRs/SPECs (**terminal**: never move again).
- `rejected/` — Dropped proposals kept with rationale (**terminal**: never move again).

## Rules

- **Conflict-free naming:** Name every RFC `YYYY-MM-DD-<slug>.md` (lowercase kebab-case; copy [_template.md](_template.md)) instead of sequential IDs so parallel contributors and agents never collide.
- **Single source of truth:** Omit `- **Status:**` inside RFC files; directory location is the sole status.
- **Link safety:** `AGENTS.md`, `RULES.md`, `docs/decisions/`, and `docs/specs/` must never link into `open/` or `parked/`. When accepting an RFC, `git mv` it to `promoted/` in the same commit as its ADR/SPEC, then link to `promoted/`.

## Quick Ideas

> Maintainer scratchpad only — parallel contributors/agents should open a file in `open/` instead of appending here to avoid merge conflicts.

- `[Open]` Dogfooding target #1 after v0.1: apply `vibe init` + `[commands]` in `vibe.toml` to an independent multi-module Python project (Modular Monolith).
- `[Parked]` Optional thin host-shim generator (`CLAUDE.md` `@AGENTS.md` pointer, `.cursor/rules/`) rendered from single canonical `AGENTS.md` (never hand-copied).
- `[Parked]` Self-describing `.blocks/` reusable verification scripts (`# /// block` TOML header + JSON stdout, inspired by `caveman`).
- `[Parked]` Three-arm agentic eval harness (`baseline` vs `terse` vs `vibe` in isolated temp dirs outside git) + prose ablation (`ponytail`/`caveman`/`pstack`).
- `[Parked]` Evaluate a single-binary Go/Rust port only if non-Python users hit runtime friction after public release.
