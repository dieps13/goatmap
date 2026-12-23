# SPEC: config-protection Gate

- **Status:** Accepted
- **Release:** [v0.1](../../releases/v0-1.md)

## Scope

### In Scope
- Diff-scoped protection preventing coding agents from weakening or deleting repository gate/linter/boundary configurations silently.

### Out of Scope
- Validating config file syntax (handled by `vibe doctor`).
- Blocking initial creation (`A` / untracked) of newly added config files.

## Contract

Follows [CLI Contract](../core/cli-contract.md) and runs in `--stage fast` and `--stage full`:
- **Target paths:** MUST match changed paths against `gates.protected_configs` in `vibe.toml` (defaults: `vibe.toml`, `.githooks/*`; repositories add their own tool configs such as `ruff.toml`, `tach.toml`, `pyrightconfig.json`, or `tsconfig.json` directly in `vibe.toml`).
- **Change semantics:** MUST allow newly created (`A` or untracked) config files, and MUST fail (`1`) on modified (`M`), renamed (`R`), or deleted (`D`) protected configs unless `--allow-config-change` is explicitly passed.
- **Pre-commit override:** `.githooks/pre-commit` forwards `--allow-config-change` to `vibe check --stage fast` only when `VIBE_ALLOW_CONFIG_CHANGE=1` is explicitly set; all other `fast` gates remain enforced so human-approved config commits never need `git commit --no-verify`.
- **v0.3 ratchet and exception integration:** When `allow_config_change` is false, modified (`M`) protected files pass silently only if every changed line strictly tightens a declared ratchet with identical non-ratchet bytes, or if the sole semantic change in `vibe.toml` (or `.vibe/vibe.toml`) removes `[[gates.exceptions]]` entries per [Ratchets and Exceptions](ratchets-and-exceptions.md). Deletions (`D`), renames (`R`), and type changes (`T`) remain blocked.

## Invariants & Failure Modes

- Protected glob matching MUST normalize Windows backslashes (`\`) to POSIX forward slashes (`/`).
- Git diff failures or invalid `--base <ref>` MUST fail closed with exit `2`.

## Verification Matrix

| Case | Input / Scenario | Expected Exit | Expected Behavior |
| :--- | :--- | :---: | :--- |
| Good | Newly added `tach.toml` (`A`/untracked) | `0` | Allows first-time creation cleanly |
| Good | Modified `vibe.toml` with `--allow-config-change` | `0` | Explicit override permits the change |
| Bad | Modified or deleted `vibe.toml`, `.githooks/pre-commit`, or `tach.toml` without override | `1` | Emits `[FAIL] config-protection <file> | fix: revert or pass --allow-config-change` |
| Good | `.githooks/pre-commit` with `VIBE_ALLOW_CONFIG_CHANGE=1` on approved protected config diff (other gates clean) | `0` | Passes `config-protection` and runs all other `fast` gates |
| Bad | `.githooks/pre-commit` with `VIBE_ALLOW_CONFIG_CHANGE=0` or unset on modified protected config | `1` | Blocks commit with `protected-config-changed` |
| Bad | `.githooks/pre-commit` with `VIBE_ALLOW_CONFIG_CHANGE=1` when another `fast` gate fails | `1` | Passes `config-protection` but fails on the violating gate (e.g., `doc-check`) |
| Error | Invalid `--base` git reference | `2` | Fails closed with git error |

## Acceptance Criteria

- [x] Tests cover both allow (`A`/untracked and `--allow-config-change`) and block (`M`/`D` on `vibe.toml`, `.githooks/*`, `tach.toml`) scenarios.
- [x] Windows path normalization tests confirm globs match across `\` and `/`.
- [x] Pre-commit hook E2E tests confirm `VIBE_ALLOW_CONFIG_CHANGE=1` forwards `--allow-config-change` while keeping all other `fast` gates enforced, and unset/`0` stays blocked.
