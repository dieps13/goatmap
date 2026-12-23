# ADR: CI Workflow Security Gate and Language Adapter Recipes / Skill Lint

- **Status:** Accepted
- **Date:** 2026-12-24
- **Promoted RFCs:** [CI Workflow Security Gate and Anti-Skip Aggregator](../rfcs/promoted/2026-12-22-ci-workflow-security-gate.md), [Language Adapter Recipes & Bundled SKILL.md Packs](../rfcs/promoted/2026-12-21-skills-lsp-mcp-language-adapters.md)

## Context

v0.4 delivered conditional worktree guards, rebase-safe `git patch-id --stable` verdict reuse, the scoped Markdown memory vault under the 5th top-level CLI verb (`memory`), and append-only convergence audits. Two remaining technical RFCs complete the full architectural vision before pre-launch rebranding:

1. Repositories using GitHub Actions remain exposed to unpinned action tags, overly broad `permissions:`, `persist-credentials: true`, untrusted `pull_request_target`/`workflow_run` head checkouts, workflow-level `id-token: write`, JS installs missing `--ignore-scripts`, and silently skipped required CI checks.
2. Onboarding non-Python repositories (TypeScript, Go, Rust) onto `[commands]`, `floor_patterns`, and standalone `SKILL.md` packs still requires manual boilerplate without copy-paste recipes or a zero-dep skill safety linter -- while Vibe must keep zero runtime dependencies and zero stack plugins.

## Decision

1. Preserve zero runtime dependencies (`dependencies = []`, Python `>= 3.11` stdlib only), zero stack plugins (no `vibe.plugins`), the four one-way `tach.toml` packages (`vibe.core`, `vibe.assets`, `vibe.gates`, `vibe.cli`) with **no `tach.toml` changes**, and the exact five top-level CLI verbs (`init`, `check`, `doctor`, `map`, `memory`).
2. **Optional `full` core gate `ci-security` (`src/vibe/gates/ci_security.py`) and anti-skip aggregator recipe (`docs/recipes/ci/`):**
   - Statically inspect `.github/workflows/*.{yml,yaml}` with pure stdlib parsing (no PyYAML, no `shell=True`, symlink/hardlink/size/UTF-8 safe).
   - Enforce 40-hex commit SHA pins on third-party `uses:` references, minimal explicit `permissions:` (`{}` or read-only scopes), `persist-credentials: false` on `actions/checkout`, no untrusted `pull_request_target`/`workflow_run` head checkouts, no workflow-level `id-token: write`, and `--ignore-scripts` on JS package installs (`npm`/`pnpm`/`yarn`/`bun`).
   - Ship a runnable stdlib aggregator recipe `docs/recipes/ci/ci_green.py` plus setup guide `docs/recipes/ci/README.md` (`if: always()`, `--expect <jobs>`, failing on `failure`, `cancelled`, `skipped`, missing, or unlisted jobs).
   - Keep `ci-security` opt-in in `OPTIONAL_CORE_GATES` (stage `full`); recommend `actionlint`/`zizmor` via `[commands]` for deeper external YAML analysis.
3. **Optional `full` core gate `skill-lint` (`src/vibe/gates/skill_lint.py`), language adapter recipes (`docs/recipes/languages/`), and starter pack (`skills/vibe-harness/`):**
   - Validate standalone `SKILL.md` packs under `skills/*/SKILL.md` and `.agents/skills/*/SKILL.md` using pure stdlib parsing.
   - Enforce the `agentskills.io` 6-key frontmatter allowlist (`name`, `description`, `license`, `compatibility`, `metadata`, `allowed-tools`), `< 20 KB` (`20480` bytes) compaction-cut size cap, one-hop `references/` reachability with zero sibling escapes (`../`), zero dev test files (`test-*.md`/`*_test.md`), zero host-specific env vars (`${CLAUDE_PROJECT_DIR}`, etc.), zero pipe-to-shell/prompt-injection/unsafe flags (`curl|sh`, `irm|iex`, `--dangerously-*`, `--no-verify`, hidden/bidi Unicode), and canary invariant parity across mirror copies when present.
   - Publish copy-paste `[commands]` / LSP / MCP / `floor_patterns` recipes in `docs/recipes/languages/{README,python,typescript,go,rust}.md`, including fail-closed JSON wrapper guidance for exit-0-on-findings scanners (such as `semgrep` or `axe`).
   - Ship one minimal starter pack `skills/vibe-harness/{SKILL.md,references/commands.md}` that passes `skill-lint` cleanly.
   - Keep `skill-lint` opt-in in `OPTIONAL_CORE_GATES` (stage `full`) with `DEFAULT_ENABLED_GATES` unchanged.

## Consequences

- GitHub Actions supply-chain drift and silently skipped required jobs gain deterministic stdlib checks without adding runtime dependencies.
- Non-Python repositories gain copy-paste onboarding recipes and validated standalone `SKILL.md` packs without reintroducing language plugins or expanding the CLI surface.
- Only one RFC remains in `docs/rfcs/open/` (`2026-12-16-public-rebrand.md`, pre-launch only).
