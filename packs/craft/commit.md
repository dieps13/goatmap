# Commit Standard

## When to Use

Read this file only after a human explicitly authorizes `git commit` or `git push`.

## Standard

- Use Conventional Commits format: `<type>(<scope>): <imperative summary>`.
- Allowed types: `feat`, `fix`, `docs`, `refactor`, `test`, `chore`, `build`, `ci`.
- Keep each commit focused on one logical slice; do not mix unrelated cleanups.
- Never commit secrets, temp files, or unapproved protected file changes.
- Work on `fix/<slug>`, `feat/<slug>`, or `spike/<slug>` branches when `[git].protect_branches` is active; never pass `--allow-main` or set `GOAT_ALLOW_MAIN=1` without explicit human approval.
- Verify staged files with `git diff --cached --stat` before committing.

## Verification

Run `baa check --fast` (wired via `.githooks/pre-commit`) before committing.
