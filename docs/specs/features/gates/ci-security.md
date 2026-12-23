# SPEC: ci-security Gate and Anti-Skip Aggregator Recipe

- **Status:** Accepted
- **Release:** [v0.5](../../releases/v0-5.md)

## Scope

### In Scope
- Optional `full`-stage core gate `ci-security` in `src/vibe/gates/ci_security.py` using Python stdlib only.
- Static security checks across `.github/workflows/*.{yml,yaml}` without third-party YAML parsers or `shell=True`.
- Runnable stdlib anti-skip CI aggregator recipe `docs/recipes/ci/ci_green.py` and usage guide `docs/recipes/ci/README.md`.
- Registration in `OPTIONAL_CORE_GATES` and `vibe.gates.__init__` (Slice 3).

### Out of Scope
- Replacing dedicated YAML AST scanners such as `actionlint` or `zizmor` (recommended via `[commands]`).
- Modifying repository `.github/workflows/` automatically or contacting the GitHub API.

## Contract

Follows shared exit codes in [CLI Contract](../core/cli-contract.md) and safety invariants in [Runtime Safety](../core/runtime-safety.md):
- **Discovery & skipping:** Scan `.github/workflows/` for regular `.yml` and `.yaml` files. When `.github/workflows/` is absent or contains no workflow files, return `skip` (non-blocking `exit 0`).
- **Safety checks (`exit 2`):** Enforce `ensure_within_root`, refuse symlinks, junctions, hardlinks, non-regular files, files `> 2 MB`, and invalid UTF-8 / UTF-16 / UTF-32 BOMs (`SafetyError` -> gate status `"error"`, `exit 2`).
- **Static workflow rules (`exit 1`):**
  - `ci-unpinned-action`: Any non-local, non-docker `uses:` reference (`owner/repo[@ref]` or `owner/repo/path@ref`) whose ref is not a 40-hex commit SHA (`^[0-9a-fA-F]{40}$`). Local `./...` and `docker://...` are exempt (commented lines ignored).
  - `ci-broad-permissions`: Missing top-level `permissions:`, or any scope set to `write` (`write-all`, or `<scope>: write`) at workflow level; `permissions: {}` or `read` scopes pass (and `id-token: write` emits `ci-id-token-write` specifically).
  - `ci-id-token-write`: Workflow-level `id-token: write` is forbidden.
  - `ci-persist-credentials`: `actions/checkout` step missing `persist-credentials: false` in its `with:` block, or explicitly setting `persist-credentials: true`.
  - `ci-untrusted-checkout`: Workflow triggered by `pull_request_target` or `workflow_run` containing an `actions/checkout` step whose `with.ref` references untrusted head refs (`github.event.pull_request.head`, `github.event.workflow_run.head_sha`, `github.head_ref`, etc.).
  - `ci-js-ignore-scripts`: JS package install commands inside `run:` blocks (`npm install`, `npm ci`, `pnpm install`, `yarn install`, `bun install`) missing `--ignore-scripts`.
- **No raw secret echoes:** Findings report rule ID, workflow path, line number, and actionable fix without echoing secret-bearing values or raw token lines.
- **Anti-skip aggregator (`docs/recipes/ci/ci_green.py`):**
  - Accepts `--expect <job>` (repeatable or comma-separated) and `--needs-json <json-or-file>` (or stdin via `-`).
  - Fails closed (`exit 1`) on any job with result `failure`, `cancelled`, `skipped`, missing expected job, or unlisted unexpected job.
  - Exits `0` only when the observed job set matches `--expect` exactly and every job has result `success`.
  - Exits `2` on invalid CLI args, malformed JSON, missing file, or non-string/invalid job entries.

## Invariants & Failure Modes

- Pure stdlib only; zero network calls; zero `shell=True`.
- Ignore YAML full-line comments and inline comments when evaluating `uses:`, `permissions:`, and `run:` rules.
- Preserve deterministic finding ordering by `(path, line, rule)`.

## Verification Matrix

| Case | Input / Scenario | Expected Exit | Expected Behavior |
| :--- | :--- | :---: | :--- |
| Good | No `.github/workflows/` directory | `0` | Returns `skip` cleanly |
| Good | Hardened workflow with 40-hex SHA pin, `permissions: read-all` / `contents: read`, `persist-credentials: false`, `npm ci --ignore-scripts` | `0` | Passes with zero findings |
| Good | `ci_green.py --expect test --expect lint` with both `success` | `0` | Prints summary and exits `0` |
| Bad | Workflow with `@v4`, missing/broad `permissions:`, `id-token: write`, missing `persist-credentials: false`, `pull_request_target` head checkout, or `npm install` without `--ignore-scripts` | `1` | Emits exact matching rule IDs with line numbers and fix hints |
| Bad | `ci_green.py` with `skipped`, `failure`, `cancelled`, missing, or unlisted job | `1` | Fails closed with clear mismatch reason |
| Error | Symlink/hardlink/invalid-UTF-8 workflow file, or malformed JSON passed to `ci_green.py` | `2` | Fails closed with `error` |

## Acceptance Criteria

- [ ] `src/vibe/gates/ci_security.py` implements `run_ci_security` enforcing all 6 workflow rules using pure stdlib with symlink/hardlink/UTF-8 safety.
- [ ] `docs/recipes/ci/ci_green.py` and `docs/recipes/ci/README.md` provide a working anti-skip aggregator and GitHub Actions usage snippet.
- [ ] Unit tests in `tests/unit/test_ci_security.py` cover `good`, `bad`, and `error` fixtures for both `run_ci_security` and `ci_green.py`.
