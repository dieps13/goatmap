# RFC: Directional Threshold Ratchets and Expiring Exceptions

- **Date:** 2026-12-22
- **TL;DR:** Allow tightening quality thresholds silently while blocking loosening changes unless backed by a time-boxed `(owner, reason, expiry)` exception.

## Problem / Trigger

Binary config protection (`--allow-config-change`) treats raising a coverage/lint threshold identically to lowering it, while inline suppressions and exception rows tend to linger permanently once approved (`agent-skills/references/floor-guard.md`, `pstack/skills/correct`). Vibe needs a way to distinguish strengthening changes from weakening ones and prevent permanent debt exemptions.

## Options & Trade-offs

- **Option A -- Directional ratchets + expiring exception rows in `floor-guard` / `config-protection`:** Tightening a declared threshold (`>=` raised or `<=` lowered) passes silently; loosening fails unless paired with an explicit exception entry carrying `(owner, reason, expiry date)` that fails once expired. Deleting an exception passes silently. Ranks checks by anti-circularity (`External > Project > Suite`).
- **Option B -- Keep binary `--allow-config-change` only:** Zero extra parser logic, but every threshold bump requires a human override and temporary waivers never expire automatically.

Preference: **Option A**.

## Promotion Criteria

- Dogfooding shows repeated friction around coverage/complexity thresholds or long-lived lint waivers.
- Move this RFC to `docs/rfcs/promoted/` and publish an ADR + updated `floor-guard.md` / `config-protection.md` specs with `good`/`bad` fixtures (tighten pass, loosen fail, expired waiver fail).
