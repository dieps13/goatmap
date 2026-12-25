# Standard: Testing

## When to Use

Apply whenever adding or modifying production code, CLI behavior, core checks, or custom scripts in `goat/tools/checks/`.

## Standard

- **Prove It Fails:** Every new check, gate, parser, branch, loop, or trust-boundary rule includes tests proving both valid pass (exit `0`) and real failure (exit `1` or `2`).
- Test `good`, `bad`, and `error` cases using isolated `tmp_path` fixtures rather than mutating repo-root files.
- Keep test files under `tests/` pure ASCII; use explicit `\uXXXX` escapes when testing multi-byte UTF-8 or Windows `cp1252` failures (assert `.encode("cp1252")` raises `UnicodeEncodeError` where relevant).
- Never weaken assertions, skip failing tests silently, or mock away the exact behavior under test.
- Cover Windows path, symlink/reparse, hardlink, and UTF-8 BOM edge cases whenever touching file I/O or git utilities.

## Verification

- Run `.venv\Scripts\pytest.exe -q` and `.venv\Scripts\gmap.exe check --only tools-checks` fresh and confirm exit `0`.
