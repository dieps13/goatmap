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

- Pick scope from actual changes, stage only task-related files, inspect `git diff`, and verify no secrets are staged.
- Enforced by human review in v0.1; automated `.githooks/commit-msg` (`commit-check`) is planned for v0.1.1 ([v0-1.md](../specs/releases/v0-1.md)).
