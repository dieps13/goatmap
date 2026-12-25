# Standard: Text and Encoding Style

## When to Use

Apply to all source code, tests, templates, CLI output, commit messages, and English Markdown documentation in the main repository.

## Standard

- Write repository prose, code, docstrings, comments, tests, CLI output, and commit messages in clear English.
- Keep all source, tests, templates, and English docs pure ASCII (bytes `<= 127`) with zero emojis or decorative icons.
- Emit CLI status tags using ASCII tokens only: `[PASS]`, `[FAIL]`, `[ERR]`, `[SKIP]`.
- Keep LF (`\n`) line endings in shell scripts, hooks (`.githooks/pre-commit`), and managed templates.
- Reference paths inside `goat/docs/stds/*.md` and `goat/TERMS.md` using inline backticks rather than Markdown links.
- For Vietnamese localization files under `website/vi/` and VI locale labels in `website/.vitepress/config.mts`, UTF-8 Vietnamese text is permitted while emojis remain prohibited.

## Verification

- Run `.venv\Scripts\gmap.exe check --only tools-checks` (executes `01_ascii_text_style.py` across `src/` and `tests/`).
- Confirm zero non-ASCII bytes in English governance docs and LF endings in `.githooks/pre-commit`.
