# RFC: Language Adapter Recipes & Bundled SKILL.md Packs (Skills / LSP / MCP)

- **Date:** 2026-12-21
- **TL;DR:** Provide optional, non-runtime `SKILL.md` packs and copy-paste `[commands]` / LSP / MCP integration recipes per language (Python, TypeScript, Go, Rust) without reintroducing `vibe.plugins`.

## Problem / Trigger

[Context-First Plug-In & Adapt Architecture](../../decisions/2026-12-20-context-first-adapter-architecture.md) removed `vibe.plugins` so language intelligence stays with LSP, MCP, and Skills, while `docs/specs/releases/v0-1.md` deferred bundled `SKILL.md` packs to v0.2+. Without starter recipes, onboarding non-Python repositories onto `[commands]`, `gates.floor_patterns`, and `gates.protected_configs` requires manual setup every time.

## Options & Trade-offs

- **Option A -- Optional docs/templates recipes + opt-in `SKILL.md` packs (zero runtime coupling):** Keep Vibe core stdlib-only and 3-command (`init`, `check`, `doctor`), publish concise per-language `[commands]`/`floor_patterns` recipes (including fail-closed JSON wrappers for exit-0-on-findings scanners such as `semgrep`/`axe`) plus optional standalone `SKILL.md` packs following the `agentskills.io` 6-key frontmatter allowlist. Lint packs with a zero-dep strict YAML validator enforcing `< 20 KB` compaction-cut size cap, one-hop `references/` reachability, no sibling escapes (`../other-skill/`), no dev test files (`test-*.md`), no host-specific env vars (`${CLAUDE_PROJECT_DIR}`), no pipe-to-shell/prompt-injection phrases (`curl|sh`, `irm|iex`, `--dangerously-*`), and canary invariant parity across host copies. Low maintenance and zero plugin bloat; users still install their own LSP/MCP servers.
- **Option B -- Interactive/automatic language detection in `vibe init`:** Auto-generates `vibe.toml` `[commands]` by inspecting lockfiles (`pyproject.toml`, `package.json`, `go.mod`, `Cargo.toml`). Faster first run, but reintroduces per-language maintenance heuristics and risk of guessing wrong toolchains.

Preference: **Option A**.

## Promotion Criteria

- Dogfood `vibe init` + `[commands]` on at least one non-Python repo (TypeScript, Go, or Rust) to validate real friction.
- Move this RFC to `docs/rfcs/promoted/` and publish an ADR + SPEC keeping zero runtime dependencies and zero stack plugins, plus `good`/`bad` fixtures for the standalone skill lint rules.
