# SPEC: shortcut-debt Gate

- **Status:** Accepted
- **Release:** [v0.3](../../releases/v0-3.md)

## Scope

### In Scope
- Optional fast core gate `shortcut-debt` scanning repository source files for `shortcut:` comments and flagging entries missing a ceiling or upgrade trigger.
- Language-agnostic comment scanning across `#`, `//`, `/*`, and `--` comment markers.

### Out of Scope
- Automatically enabling `shortcut-debt` in `DEFAULT_ENABLED_GATES`.
- Integrating with external issue trackers or enforcing auto-remediation edits.

## Contract

Follows shared exit codes and output formatting in [CLI Contract](../core/cli-contract.md) and safety invariants in [Runtime Safety](../core/runtime-safety.md):
- **File discovery:**
  - Use `list_repo_files(repo_root)` to scan tracked and non-ignored files in deterministic sorted order.
  - Skip `.vibe/` state files, prose files (`.md`, `.txt`, `.rst`), binary files (containing `\x00` in the first `8192` bytes), and files larger than `2 MB`.
  - Enforce `ensure_within_root` plus symlink, hardlink, and reparse-point refusal (`refuse_hardlink=True`).
- **Comment extraction:**
  - Inspect comment text introduced by `#`, `//` (excluding URL schemes `://`), `/*`, or `--` for case-insensitive `shortcut:` markers.
  - Ignore non-comment string occurrences on code lines where no comment delimiter precedes `shortcut:`.
- **Format validation:**
  - Valid form: `shortcut: <limit>, <when to upgrade>` where both `<limit>` and `<when to upgrade>` (split on the first `,`) are non-empty after trimming whitespace and trailing `*/` block comment close markers.
  - Missing trigger (empty payload, no comma, empty `<limit>`, or empty `<when to upgrade>`) MUST fail (`exit 1`) with rule `shortcut-no-trigger`.

## Invariants & Failure Modes

- **Redaction invariant:** Findings emit `path`, `line`, `rule`, fixed message, and `fix` hint ONLY; raw source code lines and shortcut text MUST NEVER be echoed in text or `--json` output.
- Symlinks, hardlinks, unreadable files, invalid UTF-8 in source files, or git errors MUST fail closed with `exit 2`.

## Verification Matrix

| Case | Input / Scenario | Expected Exit | Expected Behavior |
| :--- | :--- | :---: | :--- |
| Good | `# shortcut: linear scan <= 500 files, switch to index at 1000` | `0` | Valid ceiling and trigger pass |
| Good | `// shortcut: cache in dict, add LRU above 10k entries` and `/* shortcut: ... */` and `-- shortcut: ...` | `0` | Passes across all 4 comment styles |
| Good | Prose `.md` mentioning `shortcut: example` and binary files | `0` | Skipped cleanly |
| Bad | `# shortcut: quick hack` or `// shortcut: temporary,` or `-- shortcut:` | `1` | Emits `[FAIL] shortcut-debt <file>:<line> \| shortcut-no-trigger` with no raw line echo |
| Error | Symlink or hardlink source file, invalid UTF-8, or non-git directory | `2` | Fails closed with `shortcut-debt-error` |

## Acceptance Criteria

- [ ] `src/vibe/gates/shortcut_debt.py` implements `run_shortcut_debt` supporting `#`, `//`, `/*`, and `--` comments while skipping `.vibe/`, prose, binary, and `> 2 MB` files.
- [ ] Unit tests in `tests/unit/test_shortcut_debt.py` verify `good`, `bad` (`shortcut-no-trigger` with strict no-source-echo assertion), and `error` (symlink, hardlink, invalid UTF-8, non-git) cases.
