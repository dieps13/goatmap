# SPEC: commit-check Gate

- **Status:** Accepted
- **Release:** [v0.3](../../releases/v0-3.md)

## Scope

### In Scope
- Optional core gate `commit-check` validating Conventional Commits messages matching [Commit Rules](../../../rules/commit.md).
- `--commit-msg-file <path>` handling for `.githooks/commit-msg` invocations, including linked Git worktrees where `COMMIT_EDITMSG` lives outside `repo_root`.
- Opt-in `.githooks/commit-msg` starter template (`githooks_commit-msg.tmpl`) installed via `vibe init --with-commit-hook`.

### Out of Scope
- Automatically enabling `commit-check` in `DEFAULT_ENABLED_GATES`.
- Rewriting commit messages interactively or checking commit-history ranges.

## Contract

Follows shared exit codes and output formatting in [CLI Contract](../core/cli-contract.md) and safety invariants in [Runtime Safety](../core/runtime-safety.md):
- **Invocation:**
  - When `vibe check` runs a stage (`--stage fast|full`) without `--commit-msg-file`, `commit-check` MUST return `status="skip"` (`exit 0`) with an informational finding noting that no commit message file was provided.
  - When explicitly targeted via `--gate commit-check` without `--commit-msg-file`, `commit-check` MUST fail closed (`status="error"`, `exit 2`).
- **Input safety:**
  - Read `<path>` (supporting linked worktree `.git/COMMIT_EDITMSG` outside `repo_root` via `root=None` after refusing symlinks, Windows reparse points, and hardlinks).
  - Enforce a strict `64 KB` (`65536`-byte) file size limit; refuse missing, directory, symlink, hardlink, oversized, or invalid UTF-8 files with `exit 2`.
- **Preprocessing:**
  - Drop all content at and after a git scissors line matching `# ------------------------ >8 ------------------------` (any `# -+ >8 -+` variant).
  - Strip comment lines starting with `#` and blank leading/trailing lines.
  - Reject empty remaining messages (`commit-empty`, `exit 1`).
- **Exempt auto-headers:**
  - Allow standard Git headers starting with `Merge ` or `Revert "` without Conventional Commits prefix parsing.
- **Header & body rules:**
  - Allowed types (exact 10 matching [Commit Rules](../../../rules/commit.md)): `feat`, `fix`, `refactor`, `perf`, `style`, `test`, `docs`, `build`, `ops`, `chore`.
  - Pattern: `<type>(<optional-scope>)<!>: <description>` where scope is non-empty without whitespace/parentheses, description starts with an ASCII lowercase letter or digit, and description MUST NOT end with `.`.
  - Header line length MUST be `<= 100` characters (`commit-header-too-long`, `exit 1`).
  - If a body is present after the header, line 2 MUST be blank (`commit-body-blank-line`, `exit 1`).

## Invariants & Failure Modes

- **No raw message leak:** Findings emit `rule`, `line`, and actionable `fix` without echoing arbitrary raw commit body text or control characters.
- Symlink, hardlink, reparse-point, missing file, >64 KB, invalid UTF-8, or missing `--commit-msg-file` under `--gate commit-check` MUST fail closed with `exit 2`.

## Verification Matrix

| Case | Input / Scenario | Expected Exit | Expected Behavior |
| :--- | :--- | :---: | :--- |
| Good | `feat(core): add commit check gate` with blank line and body | `0` | Returns `pass` |
| Good | `Merge branch 'main' into feature` or `Revert "feat: old"` | `0` | Exempt Git header passes |
| Good | Commit message with `#` comment lines and `# ------------------------ >8 ------------------------` diff scissors | `0` | Strips comments and scissors before validating |
| Good | Linked worktree `COMMIT_EDITMSG` path outside `repo_root` | `0` | Validates safely after symlink/hardlink refusal |
| Good | Stage run without `--commit-msg-file` | `0` | Returns `skip` |
| Bad | `Added new feature.` or `wip: temp` or header `> 100` chars | `1` | Fails with specific `commit-*` rule and fix hint |
| Bad | Valid header followed immediately by body line without blank line | `1` | Fails with `commit-body-blank-line` |
| Bad | Only comments / blank lines after stripping scissors | `1` | Fails with `commit-empty` |
| Error | `--gate commit-check` without `--commit-msg-file`, missing file, symlink/hardlink, >64 KB, or UTF-16 | `2` | Fails closed with `commit-check-error` |

## Acceptance Criteria

- [ ] `src/vibe/gates/commit_check.py` implements `run_commit_check` covering all 10 types, optional scope/`!`, header length, blank-line body check, comments/scissors stripping, and `Merge ` / `Revert "` exemptions.
- [ ] Unit tests in `tests/unit/test_commit_check.py` verify `good` (including linked worktree path outside `repo_root`), `bad` (`exit 1`), and `error` (`exit 2`: missing flag, symlink, hardlink, >64 KB, invalid UTF-8) cases with no raw body echo.
