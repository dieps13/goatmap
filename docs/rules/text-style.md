# Text & Encoding Style Rules

Source policy: [RULES.md](../../RULES.md).

## 1. Language & Character Rules

- All repository prose, code, docstrings, comments, tests, CLI output, and commit messages MUST be written in English.
- MUST NOT include emojis, decorative icons, or non-ASCII symbols in code, tests, CLI output, or normative documentation.
- CLI status output MUST use ASCII tags only: `[PASS]`, `[FAIL]`, `[ERR]`, `[SKIP]`.

## 2. Testing UTF-8 & Non-`cp1252` Boundaries

- Keep Python source files (`src/` and `tests/`) pure ASCII by using explicit `\uXXXX` escapes in English strings when testing multi-byte UTF-8 or Windows `cp1252` behavior (for example, `"utf8 stdout \u03b1\n"`).
- Prefer asserting `.encode("cp1252")` fails with `UnicodeEncodeError` before verifying UTF-8 stream handling.

## 3. Enforcement

- Enforced by human review prior to Slice 4.
- Mechanical enforcement belongs in `.vibe/checks/*.py` once `custom-checks` is active ([custom-checks.md](../specs/features/gates/custom-checks.md)).
