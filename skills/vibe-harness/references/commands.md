# Vibe CLI Command Reference

Vibe exposes five top-level verbs. All commands honor `--json`, `--non-interactive`, and strict `0` / `1` / `2` exit codes.

## `vibe init`

Attach Vibe to a Git repository without overwriting user-owned configuration:

- `vibe init --install-hooks`: scaffold `.vibe/`, `vibe.toml`, managed `AGENTS.md` block, and `.githooks/pre-commit`.
- `vibe init --with-docs --install-hooks`: also scaffold starter `RULES.md`, `docs/rules/swarm.md`, and `docs/{decisions,specs,rfcs}/`.
- `vibe init --with-commit-hook --install-hooks`: also scaffold `.githooks/commit-msg`.
- `vibe init --local`: zero-tracked-file attach inside `.vibe/` only.

## `vibe check`

Run deterministic core gates and repository-defined `[commands]`:

- `vibe check --stage fast`: pre-commit loop (fast core gates plus `[commands].fast`).
- `vibe check --stage full`: full verification (adds `custom-checks` and `[commands].full`).
- `vibe check --gate <id>`: target a single core gate or command ID.
- `vibe check --stage fast --reuse-verdict`: reuse passing patch-id verdict cache entries.
- `vibe check --stage full --record <work-dir>`: persist machine-recorded evidence JSON and sanitized log.

## `vibe doctor`

Inspect repository health, work tracks, worktree state, and spec convergence:

- `vibe doctor`: validate environment, manifest drift, line endings, and git hooks.
- `vibe doctor --work`: inspect `.vibe/work/` build, debug, and legacy tracks plus DAG states.
- `vibe doctor --work --mermaid`: emit a Mermaid dependency graph for DAG plans.
- `vibe doctor --worktree --review-base <ref>`: inspect worktree guard state and review package.
- `vibe doctor --converge <spec> --plan <plan>`: audit convergence against spec markers and plan ownership.

## `vibe map`

Generate a compact, nonce-fenced repository symbol map:

- `vibe map`: print a bounded summary of source symbols and files.

## `vibe memory`

Manage scoped immutable Markdown notes under `.vibe/memory/`:

- `vibe memory add --scope <project|team> --tag <tag> --body "<text>"`: store a note scanned for secrets and invisible Unicode.
- `vibe memory recall "<query>" --scope <project|team> --max-tokens <n>`: retrieve matching notes within budget.
- `vibe memory supersede <entry-id> --body "<text>"`: replace an entry without mutating history.
- `vibe memory history <entry-id>`: inspect supersede lineage.
- `vibe memory doctor`: validate memory integrity and safety invariants.
