# Mandatory Repository Rules

## Scope and Authorization

- Execute only the approved slice scope; stop at the Human Review Gate after each slice.
- Never run `git commit`, `git push`, or destructive git operations without explicit human authorization.
- Never add runtime dependencies to `pyproject.toml` (`dependencies = []` for v0.1); core must use Python `>= 3.11` stdlib only.

## Architecture and Boundaries

- `vibe.core` must never import from `vibe.gates`, `vibe.plugins`, or `vibe.cli`.
- `vibe.gates` and `vibe.plugins` may import only `vibe.core`.
- `vibe.cli` orchestrates `core`, `gates`, and `plugins` through public package exports only.
- Never weaken `tach.toml`, `pyproject.toml` lint rules, or test assertions to make a failing check pass.

## Cross-Platform and Safety Invariants

- Reconfigure `sys.stdout` and `sys.stderr` to UTF-8 (`errors="replace"`) at CLI entry; emit ASCII status tags (`[PASS]`, `[FAIL]`, `[ERR]`, `[SKIP]`).
- Use `pathlib.Path` everywhere and explicit `encoding="utf-8"` / `encoding="utf-8-sig"` on file I/O.
- Never use `subprocess(..., shell=True)` or `os.system` (enforced by Ruff `S602`, `S604`, `S605`).
- Never rely on symlinks inside the repository; refuse symlinks when reading/writing managed files.
- Never echo secret values or raw source lines in security/floor-guard output; print `rule` and `file:line` only.
- Preserve strict CLI exit codes: `0` pass, `1` blocking violation, `2` tool/config/invocation error (never convert `2` to `0`).

## Context Budget and Decisions

- Keep router files (`AGENTS.md`, `RULES.md`, `INDEX.md`) at `<= 200` lines and `< 20,000` bytes.
- `docs/decisions/` is append-only; supersede old decisions with a new numbered ADR rather than rewriting history.
- Keep all main repository prose, code, comments, and commit messages in English.

## Anti-Rationalization Rules

| Excuse | Required Action |
| :--- | :--- |
| "Change is too small to need a test." | Any branch, loop, parser, or trust boundary gets a test. |
| "Only edited one file; skip full checks." | Run `ruff`, `pyright`, `tach`, and `pytest` fresh before claiming done. |
| "Add `# noqa` / `# type: ignore` to unblock." | Fix the root cause; never suppress a linter or type error without human approval. |
| "Edit `tach.toml` so module A can import B." | Respect the boundary or propose an ADR for human approval first. |
| "Only updated Markdown docs." | Still verify links, budgets, and test suite status honestly. |
