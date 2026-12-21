# RFC: Rebase-Safe Verdict Carry-Over (`git patch-id`)

- **Date:** 2026-12-16
- **TL;DR:** Store `git patch-id` alongside passing check verdicts so unchanged rebased commits can prove prior verification without blind trust.

## Problem / Trigger

Rebasing a feature branch changes commit SHAs and forces redundant full check runs even when the underlying patch diff is identical (`pstack` audit finding).

## Options & Trade-offs

- **Option A -- Key cached pass verdicts by `git patch-id` plus check config digest:** Safely skips redundant re-runs when both patch content and `vibe.toml`/toolchain rules are unchanged; fails closed (re-runs checks) on any mismatch.
- **Option B -- Always re-run `vibe check --stage full` after rebase:** Simplest and eliminates cache-invalidation bugs, at the cost of slower inner loops on large repositories.

## Promotion Criteria

- Dogfooding on larger repositories shows post-rebase re-verification becoming a real bottleneck.
- Move this RFC to `docs/rfcs/promoted/` and publish an ADR + SPEC proving strict invalidation (any config, base-branch, or patch change invalidates the cached verdict).
