# ADR: Quality Gates, Threshold Ratchets, and Init Hygiene

- **Status:** Accepted
- **Date:** 2026-12-23
- **Promoted RFCs:** [Conventional Commits Gate](../rfcs/promoted/2026-12-16-commit-check-gate.md), [Shortcut Technical Debt Gate](../rfcs/promoted/2026-12-16-shortcut-debt-gate.md), [Git-Backed Spec Freshness Markers](../rfcs/promoted/2026-12-22-spec-freshness-markers.md), [Directional Threshold Ratchets and Expiring Exceptions](../rfcs/promoted/2026-12-22-threshold-ratchets-and-expiring-exceptions.md), [Target-Repo LF Line-Ending Safety](../rfcs/promoted/2026-12-21-init-gitattributes-lf-safety.md), [Optional Swarm & Conditional Worktree Rules](../rfcs/promoted/2026-12-21-init-swarm-worktree-template.md)

## Context

v0.2 delivered multi-slice DAG coordination (`Depends-On` / `Owns` / `--mermaid`), zero-footprint local attach (`vibe init --local`), and bounded symbol mapping (`vibe map`). Six concrete quality and onboarding gaps remain before tackling v0.4 multi-agent runtime primitives:

1. Conventional Commits (`docs/rules/commit.md`) still depend on manual review without an automated `commit-msg` gate.
2. Pragmatic `shortcut:` comments rot silently when no ceiling or upgrade trigger is enforced.
3. Static link checks in `doc-check` verify paths exist, not whether specs have drifted behind code symbols they claim to enforce.
4. Binary `config-protection` treats raising a quality threshold identically to lowering it, and temporary exceptions never expire automatically.
5. Windows repositories with `core.autocrlf=true` can introduce CRLF into `.githooks/*` or drift `.vibe/manifest.json` SHA-256 digests without clear guidance from `vibe doctor`.
6. Target repositories initialized via `vibe init` lack concise conditional worktree/swarm guidance in `AGENTS.md` and `--with-docs`.

## Decision

1. Preserve zero runtime dependencies (`dependencies = []`, Python `>= 3.11` stdlib only), the four one-way `tach.toml` packages (`vibe.core`, `vibe.assets`, `vibe.gates`, `vibe.cli`), and the four top-level CLI verbs (`init`, `check`, `doctor`, `map`) without adding any new verb.
2. Add three optional core gates under `vibe check`: `commit-check`, `shortcut-debt`, and `spec-freshness`. Keep `DEFAULT_ENABLED_GATES` unchanged so existing repositories stay backwards-compatible, while reserving all three IDs in `vibe.core.config` so `[commands]` entries cannot collide with them.
3. Specify `commit-check` to accept `--commit-msg-file <path>` (invoked from opt-in `.githooks/commit-msg`), validate Conventional Commits matching `docs/rules/commit.md` (10 allowed types: `feat`, `fix`, `refactor`, `perf`, `style`, `test`, `docs`, `build`, `ops`, `chore`; allow standard Git `Merge ` and `Revert "` headers), skip cleanly during stage runs without `--commit-msg-file`, and fail closed (`exit 2`) when explicitly targeted via `--gate commit-check` without `--commit-msg-file`.
4. Specify `shortcut-debt` to scan non-prose repository source files for `shortcut:` comments across `#`, `//`, `/*`, and `--` comment markers, requiring `shortcut: <limit>, <when to upgrade>` and failing (`exit 1`, `shortcut-no-trigger`) without echoing raw source lines.
5. Specify `spec-freshness` to strip fenced code blocks and inline code spans before parsing `<!-- enforced: <rel-posix-path>::<symbol> -->` and optional `Last verified: YYYY-MM-DD` in specs and ADRs, emitting five truthful states: `FRESH` (`0`), `UNVERIFIED` (`0`/skip on shallow clones, uncommitted/untracked targets, or missing `Last verified:`), `STALE` (`1`), `ORPHANED` (`1`), and `UNKNOWN` (`1`).
6. Extend `vibe.toml` `[gates]` with optional `[[gates.ratchets]]` (`id`, `file`, `pattern`, `direction` in `min|max`, `tier` in `external|project|suite` ranked `external > project > suite`) and `[[gates.exceptions]]` (`id`, `owner`, `reason`, `expiry` ISO `YYYY-MM-DD`):
   - Tightening a declared threshold passes silently (including in `config-protection` when every changed line in a protected config file matches a tightening ratchet).
   - Deleting an exception entry from `vibe.toml` passes silently when `gates.exceptions` is a strict subset of the prior config and no other config field changed.
   - Loosening a threshold without an unexpired matching exception fails (`exit 1`, `ratchet-loosened`); any expired exception fails (`exit 1`, `exception-expired`).
7. Extend `vibe doctor` with a `line-endings` check: fail (`exit 1`, `hook-crlf`) when `.githooks/pre-commit` or `.githooks/commit-msg` contains CRLF (`\r\n`); emit a non-blocking advisory (`skip`, `exit 0`, `autocrlf-lf-advisory`) when `git config core.autocrlf` is `true` and `.gitattributes` does not pin LF (`* ... eol=lf` or both `.githooks/*` and `.vibe/*` with `eol=lf`); pass (`exit 0`) otherwise.
8. Add a concise 1-2 line conditional worktree/swarm pointer to `src/vibe/assets/templates/AGENTS.md.tmpl`, add `docs/rules/swarm.md` (`rules_swarm.md.tmpl`) to `DOCS_INIT_TEMPLATES` (`--with-docs`), and ship `githooks_commit-msg.tmpl` wired via opt-in `vibe init --with-commit-hook` (leaving `--local` non-invasive and rejecting `--local --with-commit-hook`).

## Consequences

- Repositories can enforce Conventional Commits, tracked shortcut triggers, spec-to-code freshness, directional threshold ratchets, and expiring waivers using pure Python stdlib with strict `0`/`1`/`2` exit codes.
- Windows users receive immediate CRLF hook failure detection and non-invasive `autocrlf` LF advisories without Vibe silently rewriting target `.gitattributes` files.
- Default `vibe init` stays minimal and well under the 200-line router budget while `--with-docs` ships portable swarm/worktree rules.
- Seven remaining open RFCs (`conditional-worktree-guard`, `patch-id-verdict-reuse`, `memory-vault`, `convergence-audit`, `ci-workflow-security-gate`, `skills-lsp-mcp-language-adapters`, `public-rebrand`) remain deferred to v0.4, v0.5, and pre-launch.
