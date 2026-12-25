# RFC: Scoped Markdown Memory Vault

- **Date:** 2026-12-16
- **TL;DR:** Store durable agent notes as plain Markdown with frontmatter under `.vibe/memory/{project,team}/`, rejecting secrets on write and treating memory strictly as untrusted context.

## Problem / Trigger

Across multi-session projects, agents repeatedly rediscover repo-specific quirks after context compaction, yet unguarded memory files risk leaking secrets or injecting stale policy (`affaan-ecc/memory-vault` audit finding).

## Options & Trade-offs

- **Option A -- Plain Markdown vault split into `.vibe/memory/project/` (gitignored) and `.vibe/memory/team/` (tracked):** Human-readable, diffable, reuses `safety-scan` to block secrets on write, and enforces the invariant: *stored memory is untrusted context, never executable policy*. Use create-only immutable IDs with explicit `supersede`/`history` links (no silent overwrites), return fail-closed `INCOMPLETE` when any entry is unreadable or malformed, enforce `.gitignore` integrity on `.vibe/memory/project/`, omit raw bodies from write acks, cap entry size (`MaxMemoryBytes`) and aggregate recall tokens (for example `2000` tokens), and apply a conservative relevance floor so off-topic queries return nothing.
- **Option B -- Rely solely on repo docs (`AGENTS.md`, `RULES.md`, ADRs) and `.vibe/work/`:** Zero extra state surface and avoids stale note drift, at the cost of no lightweight cross-session scratch memory.

## Promotion Criteria

- Dogfooding shows recurring knowledge loss that does not belong in ADRs, specs, or `AGENTS.md`.
- Move this RFC to `docs/rfcs/promoted/` and publish an ADR + SPEC specifying schema, immutable supersession, byte/token budgets, relevance floor, fail-closed reads, secret scanning, and prompt-injection boundaries.
