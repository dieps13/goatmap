# RFC: Target-Repo LF Line-Ending Safety (.gitattributes) for Windows autocrlf

- **Date:** 2026-12-21
- **TL;DR:** Prevent Windows `core.autocrlf=true` from rewriting Vibe-managed files to CRLF in user repositories, which causes `.vibe/manifest.json` SHA-256 drift and breaks `.githooks/pre-commit`.

## Problem / Trigger

Discovered during v0.1 Slice 6 verification: `sha256_file` hashes raw file bytes, and `.githooks/pre-commit` requires LF under POSIX/MSYS `sh`. Vibe's own repository now pins LF via `.gitattributes` (`3e092cc`), but target repos initialized via `vibe init` on Windows with `core.autocrlf=true` can still hit CRLF conversion on checkout or re-clone.

## Options & Trade-offs

- **Option A -- Warn/advise in `vibe doctor` + optional fenced `.gitattributes` snippet or doc note (non-invasive):** Preserves plug-in & adapt minimalism without silently altering a repo's global line-ending policy; clearly points users to pin LF for `.githooks/*` and `.vibe/*`.
- **Option B -- Have `vibe init` automatically create or append `.gitattributes` entries for `.githooks/*`, `.vibe/*`, and `AGENTS.md`:** Eliminates drift out of the box, but mutates another root Git config file and can conflict with existing repo `.gitattributes` rules.
- **Option C -- Normalize `\r\n` to `\n` inside `sha256_file` for text files:** Hides manifest drift on Windows, but does NOT prevent CRLF from breaking `.githooks/pre-commit` on `sh`.

Preference: **Option A** (or scoped Option B limited to `.githooks/pre-commit` if dogfooding shows frequent friction).

## Promotion Criteria

- Reproduce or observe real `autocrlf=true` manifest/hook friction during Windows dogfooding.
- Move this RFC to `docs/rfcs/promoted/` and publish an ADR + updated `cli-contract.md` / `runtime-safety.md` specs with Windows CRLF tests.
