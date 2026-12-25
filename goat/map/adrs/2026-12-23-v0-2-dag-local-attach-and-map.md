# ADR: Multi-Slice DAG Coordination, Zero-Footprint Local Attach, and Codebase Map

- **Status:** Accepted
- **Date:** 2026-12-23
- **Promoted RFCs:** [Multi-Slice DAG Coordination](../rfcs/promoted/2026-12-20-plan-dag-coordination.md), [Zero-Tracked-File Local Attach](../rfcs/promoted/2026-12-22-init-local-zero-footprint-mode.md), [Codebase Symbol Map](../rfcs/promoted/2026-12-16-codebase-map.md)

## Context

v0.1.1 completed tamper-evident evidence recording (`vibe check --record`) and two-track `.vibe/work/{build,debug}/` triage ledgers. Three concrete gaps remain for multi-agent execution and brownfield adoption:

1. Parallel slices planned in advance lack mechanical dependency ordering (`Depends-On`) and disjoint file-ownership enforcement (`Owns`), leaving coordination to manual review.
2. Attaching Vibe to an existing repository still writes repo-root files (`AGENTS.md`, `vibe.toml`, `.githooks/pre-commit`) and `init --install-hooks` can overwrite pre-existing hook configurations such as `.husky` or `.git/hooks/pre-commit`.
3. Coding agents repeatedly spend search turns rediscovering existing repository symbols and helpers without a compact, deterministic directory-to-symbols index.

## Decision

1. Preserve zero runtime dependencies (`dependencies = []`, Python `>= 3.11` stdlib only) and the four one-way `tach.toml` packages (`vibe.core`, `vibe.assets`, `vibe.gates`, `vibe.cli`).
2. Expand the top-level CLI surface from 3 to 4 verbs (`init`, `check`, `doctor`, `map`), staying within the `<= 5` verb budget. Keep DAG inspection under `vibe doctor --work [--mermaid]` and zero-footprint attach under `vibe init --local`.
3. Extend immutable `plan.md` headers with optional static `- **Depends-On:**` and `- **Owns:**` fields inspected by `vibe doctor --work`:
   - Classify DAG-participating unstarted plans into `READY` vs `BLOCKED` while preserving `PENDING` for standalone non-DAG plans and empty `debug/` directories.
   - Fail closed (`exit 2`) on dependency cycles, unknown dependency targets, and invalid/unsafe `Owns` globs.
   - Block (`exit 1`) overlapping `Owns` globs across concurrent `READY` or `IN_PROGRESS` work items.
   - Emit deterministic `flowchart LR` Mermaid graphs via `vibe doctor --work --mermaid`. Vibe remains a deterministic file inspector, never an LLM orchestrator.
4. Add `vibe init --local` for zero-tracked-file brownfield attachment:
   - Resolve `.vibe/vibe.toml` in `load_config` as a fallback when root `vibe.toml` is absent.
   - Scaffold strictly inside `.vibe/` (never touching root `AGENTS.md`, `vibe.toml`, `.githooks/`, or tracked `.gitignore`).
   - Append `.vibe/` idempotently to the file resolved by `git rev-parse --git-path info/exclude` (worktree-safe, refusing symlinks/hardlinks).
   - Guard existing `core.hooksPath` and pre-existing `<git-dir>/hooks/pre-commit` against silent overwrite, printing a one-line `vibe check --stage fast` integration snippet instead.
5. Add `vibe map` as a deterministic read-only symbol mapper:
   - Use pure stdlib extension-based regex tables (no stack plugins or tree-sitter runtime dependency).
   - Discover files via `git ls-files` with `GIT_LITERAL_PATHSPECS=0` and `GIT_ICASE_PATHSPECS=0`, excluding `.vibe/` and refusing symlinks/hardlinks.
   - Prioritize shared folders (`util|helper|lib|common|shared|core|model|schema|api`), cap symbols adaptively (`3`/file normally, `1`/file when a folder exceeds `8` mapped files), enforce a strict `<= 2048`-byte default budget, and wrap untrusted text output in content-hash nonce fences.

## Consequences

- Vibe can mechanically validate parallel slice order and disjoint file ownership (starting with v0.2 Slices 2 and 3 running in parallel).
- Brownfield repositories can adopt Vibe with zero tracked-file footprint and zero hook clobbering.
- Agents gain a compact, bounded, prompt-injection-fenced symbol overview without burning search turns.
- CLI verbs grow from 3 to 4; mitigated by keeping all three capabilities strictly stdlib-only with `good`, `bad`, and `error` tests.
- Other open ideas (`commit-check`, `shortcut-debt`, `conditional-worktree-guard`, `memory-vault`, `patch-id`, `public-rebrand`, `SKILL.md` packs) remain deferred until separately promoted.
