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
- **Target paths:** MUST match changed paths against `gates.protected_configs` in `vibe.toml` (`vibe.toml`, `.githooks/*`) merged with active stack protected configs from [Plugin Contract](../plugins/contract.md) (e.g., `ruff.toml`, `.ruff.toml`, `tach.toml`, `pyrightconfig.json` from [Python Pack](../plugins/python.md)).
- **Change semantics:** MUST allow newly created (`A` or untracked) config files, and MUST fail (`1`) on modified (`M`), renamed (`R`), or deleted (`D`) protected configs unless `--allow-config-change` is explicitly passed.

## Invariants & Failure Modes

- Protected glob matching MUST normalize Windows backslashes (`\`) to POSIX forward slashes (`/`).
- Git diff failures or invalid `--base <ref>` MUST fail closed with exit `2`.

## Verification Matrix

| Case | Input / Scenario | Expected Exit | Expected Behavior |
| :--- | :--- | :---: | :--- |
| Good | Newly added `tach.toml` (`A`/untracked) | `0` | Allows first-time creation cleanly |
| Good | Modified `vibe.toml` with `--allow-config-change` | `0` | Explicit override permits the change |
| Bad | Modified or deleted `vibe.toml`, `.githooks/pre-commit`, or `tach.toml` without override | `1` | Emits `[FAIL] config-protection <file> | fix: revert or pass --allow-config-change` |
| Error | Invalid `--base` git reference | `2` | Fails closed with git error |

## Acceptance Criteria

- [ ] Tests cover both allow (`A`/untracked and `--allow-config-change`) and block (`M`/`D` on `vibe.toml`, `.githooks/*`, `tach.toml`) scenarios.
- [ ] Windows path normalization tests confirm globs match across `\` and `/`.
