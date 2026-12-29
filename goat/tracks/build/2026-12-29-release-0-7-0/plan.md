# Plan: Release v0.7.0 (GitHub Tag and Plugin Update)

- **Spec:** [CLI Contract](../../../map/specs/features/core/cli-contract.md)
- **Standard:** [release.md](../../../craft/release.md)

## Scope

1. Bump all 13 versioned surfaces from `0.6.0` to `0.7.0` (including approved protected `pyproject.toml`), update `@v0.6.0` action refs to `@v0.7.0`, and finalize `## [0.7.0] - 2026-12-29` in `CHANGELOG.md` (keeping an empty `## [Unreleased]` header above).
2. Polish two minor pre-release wording items: update plugin manifest descriptions (`prod, lab, and rnd`) and remove stale `surveys/` reference from `README.md`.
3. Close this track with `baa check --record build/2026-12-29-release-0-7-0` on a clean commit, merge PR into `main`, cut GitHub Release/Tag `v0.7.0` (no PyPI publish), and update the global `agy` plugin.

## Verification

- `.venv\Scripts\baa.exe --version`
- `.venv\Scripts\baa.exe check --allow-protected` (before commit)
- `.venv\Scripts\baa.exe check --record build/2026-12-29-release-0-7-0` (after commit)
- `.venv\Scripts\baa.exe status --all` and `.venv\Scripts\baa.exe check`
