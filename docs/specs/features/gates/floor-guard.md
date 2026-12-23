# SPEC: floor-guard Gate

- **Status:** Accepted
- **Release:** [v0.1](../../releases/v0-1.md)

## Scope

### In Scope
- Diff-scoped detection of newly added linter/type/coverage/test suppressions and evasion stubs.
- Diff-scoped protection against deleted test functions or net-reduced assertions in modified test files.

### Out of Scope
- Blocking pre-existing suppressions outside the current diff.
- Running the test suite itself (covered by `[commands]` in [External Commands](external-commands.md)).

## Contract

Follows [CLI Contract](../core/cli-contract.md) and runs in `--stage fast` and `--stage full`:
- **Diff scope:** MUST inspect added/modified hunks from `git diff --unified=0 <base>` plus non-ignored untracked files (`<base>` defaults to `HEAD`, or index/working tree on unborn HEAD).
- **Suppressions:** MUST fail (`1`) on newly added suppression directives including Python `# noqa`, `# type: ignore`, `# pragma: no cover`, `pytest.mark.skip`, `pytest.mark.xfail`, cross-tool `nosemgrep` and `gitleaks:allow`, plus custom regex/literal patterns configured via `gates.floor_patterns` in `vibe.toml` ([External Commands](external-commands.md)).
- **Evasion stubs:** MUST fail (`1`) on newly added `except: pass` (bare or broad pass-swallowing stub), `raise NotImplementedError`, and untagged `TODO`/`FIXME`.
- **Test-floor ratchet:** In modified test files (`tests/**/*.py` or `test_*.py` / `*_test.py`), `floor-guard` MUST fail (`1`) if any `def test_` function is deleted without replacement or if total `assert` statements experience a net reduction.
- **v0.3 ratchet and exception integration:** `run_floor_guard` accepts optional `today: date | None = None`, applies active unexpired `floor:<rule>:<path>` waivers to non-ratchet findings, and appends `ratchet-loosened` and `exception-expired` findings from [Ratchets and Exceptions](ratchets-and-exceptions.md).

## Invariants & Failure Modes

- **Redaction invariant:** Output MUST emit `file:line | rule` only and MUST NEVER echo raw added/removed source code lines.
- Invalid `--base <ref>` or non-git directories MUST fail closed with exit `2`.

## Verification Matrix

| Case | Input / Scenario | Expected Exit | Expected Behavior |
| :--- | :--- | :---: | :--- |
| Good | Adding clean function + tests in repo with untouched legacy `# noqa` | `0` | Diff is clean; legacy code outside diff ignored |
| Bad | Newly added `# noqa`, `# type: ignore`, `except: pass`, or `raise NotImplementedError` | `1` | Emits `[FAIL] floor-guard <file>:<line> | <rule>` with no source line echo |
| Bad | Deleting a `def test_*` or reducing `assert` count in modified test file | `1` | Flags test-floor regression |
| Error | Invalid `--base nonexistent-ref` | `2` | Fails closed with git error |

## Acceptance Criteria

- [ ] Diff tests prove both pass (`0`) on pre-existing untouched debt and fail (`1`) on newly introduced suppressions, evasion stubs, deleted tests, and net-reduced assertions.
- [ ] Tests assert no raw source code lines leak into text or `--json` output.
