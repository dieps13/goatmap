# Anti-Skip CI Aggregator Recipe

Use `docs/recipes/ci/ci_green.py` as a single required branch-protection check so skipped,
cancelled, missing, or unexpected jobs never silently pass CI.

## Why This Matters

When required jobs are skipped by path filters or upstream failures, branch protection rules
can leave pull requests green or stuck. The `ci-green` job runs with `if: always()`, validates
the exact `needs` object produced by GitHub Actions, and exits:

- `0` only when the observed job keys match `--expect` exactly and every job has `result == "success"`.
- `1` on any `failure`, `cancelled`, `skipped`, non-`success` result, missing job, or unlisted job.
- `2` on invalid CLI arguments, empty `--expect`, malformed JSON, unreadable files, or bad payload shape.

## GitHub Actions Workflow Recipe

Replace every `<40-hex-commit-sha>` placeholder with the verified 40-character commit SHA for the
action version you want to pin before committing this workflow.

```yaml
name: CI

on:
  pull_request:
  push:
    branches: [main]

permissions: read-all

jobs:
  lint:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@<40-hex-commit-sha> # v4
        with:
          persist-credentials: false
      - run: ruff check .

  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@<40-hex-commit-sha> # v4
        with:
          persist-credentials: false
      - run: pytest -q

  ci-green:
    needs: [lint, test]
    if: always()
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@<40-hex-commit-sha> # v4
        with:
          persist-credentials: false
      - uses: actions/setup-python@<40-hex-commit-sha> # v5
        with:
          python-version: "3.11"
      - name: Verify all expected jobs succeeded
        env:
          NEEDS_JSON: ${{ toJSON(needs) }}
        run: printf '%s' "$NEEDS_JSON" | python docs/recipes/ci/ci_green.py --expect lint --expect test --needs-json -
```

Configure branch protection to require `ci-green`. Passing `toJSON(needs)` through `env:` and
`--needs-json -` avoids interpolating untrusted workflow metadata directly into shell text.

## CLI Usage

Repeatable or comma-separated `--expect` flags are supported:

```text
python docs/recipes/ci/ci_green.py --expect lint --expect test --needs-json needs.json
python docs/recipes/ci/ci_green.py --expect lint,test --needs-json '{"lint":{"result":"success"},"test":{"result":"success"}}'
python docs/recipes/ci/ci_green.py --expect lint,test --needs-json -
```

## Deeper Workflow Scanning

The built-in `ci-security` gate uses Python stdlib only and intentionally does not replace full
YAML AST and expression-injection scanners. For deeper analysis, add `actionlint` or `zizmor`
under `[commands]` in `vibe.toml`:

```toml
[commands]
full = [
  { id = "actionlint", cmd = ["actionlint"] },
  { id = "zizmor", cmd = ["zizmor", ".github/workflows"] },
]
```
