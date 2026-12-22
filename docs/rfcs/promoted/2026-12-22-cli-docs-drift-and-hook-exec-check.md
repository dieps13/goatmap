# RFC: Self-Hosted CLI-in-Docs Drift and Hook Exec-Bit Check

- **Date:** 2026-12-22
- **TL;DR:** Introspect `vibe.cli.build_parser()` to verify documented `vibe` commands and flags never drift from code, and verify `.githooks/pre-commit` keeps git index mode `100755` even on Windows.

## Problem / Trigger

Docs (`README.md`, `AGENTS.md`, `docs/specs/features/core/cli-contract.md`, templates) easily drift from live CLI flags, and commits created on Windows (`core.filemode=false`) can silently record `.githooks/pre-commit` as `100644`, breaking execution on macOS/Linux (`100x-engineer-skill/lib/validate.mjs`, `test/fuzz-targets.test.mjs`, `caveman/skills/verbs-gate.mjs`).

## Options & Trade-offs

- **Option A -- Add a zero-dep self-hosted project check (`.vibe/checks/03_cli_docs_and_hooks.py`):** Introspects `build_parser()` directly (skipping `Out of Scope` spec sections), validates path-prefixed and chained `vibe` invocations, and verifies `git ls-files --stage .githooks/pre-commit` reports `100755`. Zero impact on target user repos (which may legitimately add `.githooks/pre-commit` on Windows before staging `+x`), zero runtime dependencies.
- **Option B -- Hard-fail inside `vibe doctor` for all user repos:** Catches `100644` everywhere, but creates noisy false failures on Windows end-user repos right after `vibe init --install-hooks && git add .`.

Chosen: **Option A**.

## Promotion Criteria

Implemented in [03_cli_docs_and_hooks.py](../../../.vibe/checks/03_cli_docs_and_hooks.py) and tested in [test_repo_checks.py](../../../tests/unit/test_repo_checks.py) (shipped in commit `2c7ea9a` alongside the v0.1.1 security hardening fixes).
