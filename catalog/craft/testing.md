# Testing Standard

## When to Use

Read when implementing new behavior, bug fixes, custom checks, or review hardening.

## Standard

- Apply two imagined edits: keep tests that fail when observable behavior breaks and pass when only internals change.
- Derive expected values independently (literals or hand-checked fixtures); never compute expected outputs with code under test.
- Prove it fails: add passing (valid) and failing (invalid/edge) cases, and verify every new check fails on a real fault or planted bug.
- Prefer real components over mocks; when mocking boundaries, mirror full real structures, avoid mock-existence assertions, and keep test-only cleanup helpers out of production classes.
- Test scripts and tools by executing them on controlled inputs and asserting exit codes (`0`, `1`, `2`) and outputs, never by grepping source text.
- Run the full configured suite without weakening assertions or suppressing linters to silence failures.

## Verification

Execute the project test command configured in `goat/config.toml` via `gmap check`.
