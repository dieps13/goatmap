# SPEC: spec-freshness Gate

- **Status:** Accepted
- **Release:** [v0.3](../../releases/v0-3.md)

## Scope

### In Scope
- Optional core gate `spec-freshness` validating `<!-- enforced: <rel-posix-path>::<symbol> -->` markers inside specs and ADRs against git commit timestamps and symbol definitions.
- Truthful five-state reporting: `FRESH`, `STALE`, `ORPHANED`, `UNVERIFIED`, and `UNKNOWN`.

### Out of Scope
- Automatically enabling `spec-freshness` in `DEFAULT_ENABLED_GATES`.
- Full AST parsing across non-Python languages or modifying spec timestamps automatically.

## Contract

Follows shared exit codes and output formatting in [CLI Contract](../core/cli-contract.md) and safety invariants in [Runtime Safety](../core/runtime-safety.md):
- **Document discovery:**
  - Scan non-template `.md` files (skipping basenames starting with `_`) under configured `paths.specs_dir` and `paths.decisions_dir` (skipping absent or `""` directories).
  - Refuse symlinks, hardlinks, and invalid UTF-8 (`exit 2`).
- **Marker and timestamp parsing:**
  - Strip fenced code blocks and inline code spans before scanning for markers or dates.
  - Marker grammar: `<!-- enforced: <rel-posix-path>::<symbol> -->` (allowing optional whitespace around `enforced:` and inside `<!-- ... -->`). Refuse unsafe relative paths (`..`, leading `/`, backslashes, drive prefixes, control chars) as `UNKNOWN` (`exit 1`).
  - Document verification date: optional `Last verified: YYYY-MM-DD` (exact calendar date; invalid dates emit `UNKNOWN`, `exit 1`).
  - Documents with zero markers are skipped silently.
- **Symbol lookup:**
  - Pure stdlib regex matching symbol definitions (`def`, `async def`, `class`, `function`, `const`, `let`, `var`, `interface`, `type`, `func`, `fn`, `struct`, `enum`, `trait`, `UPPER_CONST =`) in the target file.
- **Five truthful states:**
  1. `ORPHANED` (`fail`, `exit 1`, rule `spec-orphaned`): target file does not exist or `<symbol>` is not found in target file.
  2. `UNKNOWN` (`fail`, `exit 1`, rule `spec-unknown`): malformed marker syntax, unsafe path, or invalid `Last verified:` date.
  3. `UNVERIFIED` (`skip`, `exit 0`, rule `spec-unverified`): repository is a shallow clone (`git rev-parse --is-shallow-repository` returns `true`), target file is untracked or has uncommitted working-tree/staged changes, target has no commit timestamp, or document omits `Last verified:`. Never report `STALE` in these cases.
  4. `STALE` (`fail`, `exit 1`, rule `spec-stale`): target file is clean, tracked, non-shallow, and its latest commit date (`git log -1 --format=%cs -- <path>`) is strictly newer than `Last verified:`.
  5. `FRESH` (`pass`, `exit 0`, rule `spec-fresh`): target file is clean, tracked, non-shallow, symbol exists, and target commit date is `<= Last verified:`.

## Invariants & Failure Modes

- Shallow clones and uncommitted/untracked targets MUST report `UNVERIFIED` (`exit 0`), never false `STALE`.
- Markers inside fenced code blocks or inline code spans MUST be ignored.
- Non-git repositories, symlinked docs or targets, hardlinks, unreadable files, or git errors MUST fail closed with `exit 2`.

## Verification Matrix

| Case | Input / Scenario | Expected Exit | Expected Behavior |
| :--- | :--- | :---: | :--- |
| Good | Clean committed target with symbol and `Last verified:` >= commit date | `0` | Reports `FRESH` (`pass`) |
| Good | Marker inside fenced code block or inline code span | `0` | Ignored cleanly |
| Good | Shallow clone, dirty/untracked target, or missing `Last verified:` | `0` | Reports `UNVERIFIED` (`skip`), never `STALE` |
| Bad | Target commit date strictly newer than `Last verified:` | `1` | Reports `STALE` (`spec-stale`) |
| Bad | Missing target file or missing symbol | `1` | Reports `ORPHANED` (`spec-orphaned`) |
| Bad | Unsafe path (`../x::y`) or invalid `Last verified: 2026-99-99` | `1` | Reports `UNKNOWN` (`spec-unknown`) |
| Error | Symlinked spec/target, invalid UTF-8, or non-git directory | `2` | Fails closed with `spec-freshness-error` |

## Acceptance Criteria

- [x] `src/vibe/gates/spec_freshness.py` implements `run_spec_freshness` with fenced/inline-code stripping and all five truthful states (`FRESH`, `STALE`, `ORPHANED`, `UNVERIFIED`, `UNKNOWN`).
- [x] Unit tests in `tests/unit/test_spec_freshness.py` verify every state (including shallow-clone and dirty-tree `UNVERIFIED`), code-fence stripping, and symlink/UTF-8/non-git exit `2` errors.
