# Standard: Commits

## When to Use

Apply whenever preparing or authorizing git commits, branches, or pull requests. Never run `git commit` or `git push` without explicit human approval at Gate 2.

## Standard

- Follow Conventional Commits in English: `<type>(<optional-scope>)<!>: <description>`.
- Write `<description>` in imperative present tense, lowercase start, with no trailing period.
- Mark breaking changes with `!` before `:` or a `BREAKING CHANGE:` footer.
- Allowed types: `feat`, `fix`, `refactor`, `perf`, `style`, `test`, `docs`, `build`, `ops`, `chore`.
- Keep commits atomic by logical concern (for example: code with tests, governance docs, specs, ADRs).
- Stage only files belonging to the approved commit group; inspect `git diff --staged` before committing and confirm no secrets or temp artifacts are included.
- Never commit secrets, temp files, or unapproved protected file changes.
- Work on `fix/<slug>`, `feat/<slug>`, or `spike/<slug>` branches when `[git].protect_branches` is active; never pass `--allow-main` or set `GOAT_ALLOW_MAIN=1` without explicit human approval.
- Never bypass `.githooks/pre-commit` with `--no-verify`.

## Verification

- Confirm every commit message matches Conventional Commits syntax and matches the staged diff scope.
- Confirm `.githooks/pre-commit` ran cleanly (`baa check --fast` exit `0`) and git index mode remains `100755`.
