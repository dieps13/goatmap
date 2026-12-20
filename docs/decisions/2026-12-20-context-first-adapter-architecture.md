# ADR: Context-First Plug-In & Adapt Architecture

- **Status:** Accepted
- **Date:** 2026-12-20
- **Supersedes:** [v0.1 Architecture and Boundaries](2026-12-16-v0-1-architecture-and-boundaries.md) (stack plugins, 4-command CLI, and opinionated default docs scaffolding)
- **Promoted RFC:** [Plug-In & Adapt Mode](../rfcs/promoted/2026-12-20-plugin-adapt-non-invasive-init.md)

## Context

Early v0.1 design modeled language support as declarative stack plugins (`vibe.plugins` and `vibe add <stack>`) and made `vibe init` scaffold Vibe's own `RULES.md` and `docs/{decisions,specs,rfcs}/` hierarchy by default. In practice, language-specific intelligence is better handled by LSP, MCP, Skills, and repository-native tooling, while maintaining stack packs bloats Vibe's scope. Likewise, imposing Vibe's folder layout on existing repositories conflicts with Vibe's core role as a lightweight, non-invasive context-management harness.

## Decision

1. Focus Vibe on context management (`AGENTS.md` routing and embedded Harness Flow, router budgets, doc/link/RFC integrity) and file/git deterministic guardrails (`doc-check`, `safety-scan`, `floor-guard`, `config-protection`, `custom-checks`). Leave language-specific understanding to LSP, MCP, Skills, and repo-native tools.
2. Remove `vibe.plugins` and `vibe add <stack>`. Narrow the v0.1 CLI surface to 3 commands (`vibe init`, `vibe check`, `vibe doctor`) and 4 one-way packages (`vibe.core`, `vibe.assets`, `vibe.gates`, `vibe.cli`). Replace `[stacks.<name>]` in `vibe.toml` with language-agnostic `[commands]` (`fast` and `full`) plus `gates.protected_configs` and `gates.floor_patterns`.
3. Adopt non-invasive plug-in & adapt integration: default `vibe init` scaffolds only Vibe's own footprint (`AGENTS.md` managed fence with embedded Harness Flow, `vibe.toml`, `.vibe/.gitignore`, `.vibe/manifest.json`, `.githooks/pre-commit`). Move `RULES.md` and `docs/{decisions,specs,rfcs}/` scaffolding behind `--with-docs`. Add optional `[paths]` mapping in `vibe.toml` so `doc-check` adapts to existing repository layouts and skips absent optional directories cleanly.

## Consequences

- Vibe becomes language-agnostic out of the box with zero per-language plugin maintenance; any repo wires its own commands and guard patterns in `vibe.toml`.
- Default `vibe init` leaves minimal footprint on pre-existing repositories while `--with-docs` preserves the starter governance layout for greenfield projects.
- Legacy `[stacks]` tables in `vibe.toml` are rejected with exit `2` and an actionable migration hint toward `[commands]`.
- `docs/decisions/2026-12-16-v0-1-architecture-and-boundaries.md` remains untouched as append-only history; this ADR supersedes only its stack-plugin, 4-command CLI, and default-docs-scaffolding clauses.
