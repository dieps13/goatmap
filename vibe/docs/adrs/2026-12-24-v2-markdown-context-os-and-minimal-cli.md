# ADR: v2 Markdown Context OS and Minimal 3-Command CLI

- **Status:** Accepted
- **Date:** 2026-12-24
- **Supersedes:** [Context-First Adapter Architecture](2026-12-20-context-first-adapter-architecture.md), [v0.5 CI Security and Language Adapters](2026-12-24-v0-5-ci-security-and-language-adapters.md)

## Context

By v0.5, Vibe had grown to 5 top-level commands, 14+ built-in and optional gates, a manifest ledger, verdict caches, a memory vault, convergence auditing, CI/skill linters, and split root/hidden directories (`docs/`, `RULES.md`, `TERMS.md`, `vibe.toml`, `.vibe/`, `skills/`). That surface raised cognitive load for humans and agents alike while duplicating controls better handled by native tools and concise Markdown governance.

The repository needs a clean reset (`0.2.0`) that delivers maximum clarity and determinism with the smallest possible CLI, file layout, and human approval friction.

## Decision

1. **Self-contained `vibe/` layout (1B + 2A):** Consolidate all repository governance under `vibe/`:
   - `vibe/config.toml` (schema `version = 2`), `vibe/.gitignore`, `vibe/RULES.md`, `vibe/PROCESS.md`, `vibe/TERMS.md`.
   - `vibe/docs/{stds,specs/{releases,features/core},adrs,rfcs/{open,promoted,rejected}}/`.
   - `vibe/works/{build,debug}/` for append-only tracked execution history (`# works/` commented in `vibe/.gitignore` for opt-in local-only tracking).
   - `vibe/tools/checks/` for repo-specific Python checks.
   - `vibe/tmp/{logs,cache}/` strictly gitignored and CLI-owned.
   - Keep `README.md` (human overview) and `AGENTS.md` (static managed-fence router) at the repo root.
2. **5-layer one-way Markdown DAG:** Enforce strict downward link direction, zero cycles via 3-color DFS, core file line/byte budgets, doc hygiene (`## Decision` in ADRs, `## Acceptance Criteria` in feature specs, no `- **Status:**` in RFCs), `--local` `vibe/` scanning, and acyclic same-day ADR links via `markdown-dag`.
3. **Whitelisted `vibe/tmp/`:** Restrict `vibe/tmp/` strictly to `logs/*.log` and `cache/*.json` with safe TTL pruning (`tmp.ttl_days`) and non-destructive foreign-file alerts.
4. **Minimal 3-command CLI:** Ship exactly `init`, `status`, and `check` with global `-C`/`--directory`, `--json`, `--debug`, and `--version`, keeping zero runtime dependencies (`dependencies = []`) and the existing 4 one-way `tach.toml` packages (`core` <- `gates`, `assets` <- `cli`).
5. **5 core checks:** `markdown-dag`, `tmp-guard`, `safety`, `protected-files`, and `tools-checks` (full mode only), plus language-agnostic `[commands].fast` and `[commands].full`.
6. **2-Gate Batch Autonomy:** Replace per-slice pauses with Gate 1 (upfront batch alignment) -> autonomous multi-agent disjoint-wave execution to green checks -> Gate 2 (final delivery review and commit approval).

## Consequences

- Legacy v1 root artifacts (`vibe.toml`, `RULES.md`, `TERMS.md`, `docs/`, `.vibe/`, `skills/`) and removed CLI commands/gates are retired from this repository.
- Historical ADRs (`2026-12-16` through `2026-12-24`) and promoted/open RFCs remain preserved as append-only history under `vibe/docs/adrs/` and `vibe/docs/rfcs/`.
- Five legacy RFCs have inline Markdown links converted to backticks so `RFC_PROMOTED` has zero outbound links and `RFC_OPEN` has zero canonical outbound links.
- Repo-specific checks (`01_ascii_text_style.py`, `02_zero_runtime_deps.py`, `03_cli_docs_and_hooks.py`) run from `vibe/tools/checks/` during full `vibe check`.
