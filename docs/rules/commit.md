# Commit Rules

Git authorization: [RULES.md](../../RULES.md). Never commit or push without explicit human approval.

All commits MUST follow Conventional Commits in English.

## 1. Format

```text
<type>(<optional-scope>)<!>: <description>

<optional body>

<optional footer>
```

- Description: imperative, present tense, lowercase start, no trailing period.
- Breaking changes: add `!` before `:` or add a `BREAKING CHANGE:` footer.

## 2. Allowed Types

| Type | Purpose |
| :--- | :--- |
| `feat` | Add, adjust, or remove functionality |
| `fix` | Bug fixes |
| `refactor` | Restructure code without behavior change |
| `perf` | Improve speed, latency, or memory |
| `style` | Formatting or whitespace only |
| `test` | Add or update test suites |
| `docs` | Documentation or specification changes |
| `build` | Build tools, dependencies, or packaging |
| `ops` | CI/CD, hooks, or infrastructure |
| `chore` | Maintenance, tooling, `.gitignore` updates |

## 3. Staging & Enforcement

- **Atomic grouped commits:** MUST NOT bundle unrelated changes into one catch-all commit. Split changes by logical concern (for example, `feat`/`fix` with its tests, `docs(specs)`, `chore(governance)`, `docs(rfcs)`) so every commit stays easy to track, review, `git bisect`, and `git revert`.
- Pick scope from actual changes, stage only files belonging to that commit group, inspect `git diff --staged`, and verify no secrets are staged.
- Automated opt-in enforcement via `.githooks/commit-msg` (`vibe init --with-commit-hook --install-hooks`) and `commit-check` (`vibe check --gate commit-check --commit-msg-file <path>`) ships in v0.3 ([v0-3.md](../specs/releases/v0-3.md)).
