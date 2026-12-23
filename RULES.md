# Mandatory Repository Rules

## Scope and Authorization

- Execute only the approved slice scope; stop at the Human Review Gate after each slice.
- Never run `git commit`, `git push`, or destructive git operations without explicit human authorization.
- Never pass `--allow-config-change` or set `VIBE_ALLOW_CONFIG_CHANGE=1` without explicit human approval of the protected config diff.
- Never add runtime dependencies to `pyproject.toml` (`dependencies = []` for v0.1); core must use Python `>= 3.11` stdlib only.

## Architecture and Boundaries

- `vibe.core` and `vibe.assets` have zero internal dependencies (`depends_on = []`).
- `vibe.gates` may import only `vibe.core`.
- `vibe.cli` orchestrates `assets`, `core`, and `gates` through public package exports only.
- Never weaken `tach.toml`, `pyproject.toml` lint rules, or test assertions to make a failing check pass.

## Cross-Platform and Safety Invariants

- Reconfigure `sys.stdout` and `sys.stderr` to UTF-8 (`errors="replace"`) at CLI entry; emit ASCII status tags (`[PASS]`, `[FAIL]`, `[ERR]`, `[SKIP]`).
- Use `pathlib.Path` everywhere and explicit `encoding="utf-8"` / `encoding="utf-8-sig"` on file I/O.
- Never use `subprocess(..., shell=True)` or `os.system` (enforced by Ruff `S602`, `S604`, `S605`).
- Never rely on symlinks inside the repository; refuse symlinks when reading/writing managed files.
- Never echo secret values or raw source lines in security/floor-guard output; print `rule` and `file:line` only.
- Preserve strict CLI exit codes: `0` pass, `1` blocking violation, `2` tool/config/invocation error (never convert `2` to `0`).

## Context Budget and Decisions

- Keep router files (`AGENTS.md`, `RULES.md`, `INDEX.md`, `docs/rfcs/README.md`) at `<= 200` lines and `< 20,000` bytes.
- `docs/rfcs/` is **non-normative**: never implement directly from an RFC; folder (`open/`, `promoted/`, `rejected/`) is the sole status (omit `Status:` inside RFC files) and normative docs may link only to `promoted/` or `rejected/`.
- `docs/decisions/` is append-only; supersede old decisions with a new dated ADR (`YYYY-MM-DD-<slug>.md`) rather than rewriting history.
- Keep all main repository prose, code, comments, tests, and commit messages in English with no emojis or decorative icons (see [docs/rules/text-style.md](docs/rules/text-style.md)).

## Anti-Rationalization Rules

| Excuse | Required Action |
| :--- | :--- |
| "Change is too small to need a test." | Any branch, loop, parser, or trust boundary gets a test. |
| "Only edited one file; skip full checks." | Run `ruff`, `pyright`, `tach`, and `pytest` fresh before claiming done. |
| "Add `# noqa` / `# type: ignore` to unblock." | Fix the root cause; never suppress a linter or type error without human approval. |
| "Edit `tach.toml` so module A can import B." | Respect the boundary or propose an ADR for human approval first. |
| "Only updated Markdown docs." | Still verify links, budgets, and test suite status honestly. |
