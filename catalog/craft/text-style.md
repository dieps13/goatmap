# Text Style and Language Standard

## When to Use

Read when authoring code, comments, CLI logs, commit messages, or repository documentation.

## Standard

- Keep code, comments, CLI output, logs, commit messages, and English docs free of emojis and decorative icons.
- Emit CLI and log status using ASCII tags only: `[PASS]`, `[FAIL]`, `[WARN]`, `[ERR]`, `[SKIP]`.
- Write identifiers, comments, docstrings, commit messages, and canonical repo docs in clear English; reply to the human in their conversation language.
- Allow non-ASCII text only in dedicated localization folders (such as `vi/`) or explicit locale config files.
- Use UTF-8 encoding everywhere and LF (`\n`) line endings in shell scripts, git hooks, and managed templates.

## Verification

Scan source, tests, and English docs for non-ASCII bytes and decorative icons (or enable `no_emoji_ascii.py`), and check shell hooks for LF endings.
