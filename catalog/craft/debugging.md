# Debugging Standard

## When to Use

Read when investigating bugs, failing tests, regressions, or unexpected runtime behavior.

## Standard

- Reproduce the failure with a minimal command or test before editing production code.
- Read the real error message, exit code, and full traceback instead of guessing the cause.
- Grep every caller of the function or contract you touch and fix the shared root cause once.
- Never mask defects with silent `try/except`, broadened catch blocks, or defensive guards for impossible states.
- Remove temporary debug statements (`print`, `console.log`, scratch dumps) before closing the task.
- Add a regression test that fails before the fix and passes after it.

## Verification

Run the new regression test and the full configured check suite via `gmap check` and confirm exit `0`.
