# RFC: CI Workflow Security Gate and Anti-Skip Aggregator

- **Date:** 2026-12-22
- **TL;DR:** Add a static GitHub Actions workflow security check and an anti-skip `ci-green` aggregator recipe to prevent supply-chain drift and silently skipped required CI jobs.

## Problem / Trigger

GitHub treats skipped required checks as passing, and common workflow footguns (`pull_request_target` checking out untrusted head refs, unpinned action tags, `persist-credentials: true`, missing `--ignore-scripts`) expose repositories that rely on automated PR checks (`affaan-ecc/scripts/ci/validate-workflow-security.js`, `100x-engineer-skill/scripts/ci-green.mjs` + `test/workflows.test.mjs`).

## Options & Trade-offs

- **Option A -- Ship a stdlib `.vibe/checks/` template + `ci-green` workflow recipe:** Statically scans `.github/workflows/*.{yml,yaml}` to require 40-hex commit SHA action pins, minimal `permissions:` (`{}` or `contents: read`), `persist-credentials: false`, no untrusted `pull_request_target`/`workflow_run` head checkouts, no workflow-level `id-token: write`, and `--ignore-scripts` on JS package installs; pairs with an `if: always()` `ci-green` aggregator passing `--expect <jobs>` that fails on `failure`, `cancelled`, `skipped`, missing, or unlisted jobs. Zero runtime dependencies and opt-in for GitHub users.
- **Option B -- Leave CI security to external SaaS scanners (zizmor/actionlint/Scorecard):** Stronger full-YAML analysis, but adds external tool setup outside Vibe's zero-dep baseline.

Preference: **Option A** (with Option B recommended via `[commands]` when repos already install `actionlint`/`zizmor`).

## Promotion Criteria

- Adopt on Vibe's own `.github/workflows/` or dogfood on a GitHub-hosted user repo and verify planted bad workflows fail cleanly.
- Move this RFC to `docs/rfcs/promoted/` and publish an ADR + SPEC or template check with `good`/`bad` fixtures.
