# SPEC: Declarative Stack Plugin Contract & vibe.toml Schema

- **Status:** Accepted
- **Release:** [v0.1](../../releases/v0-1.md)

## Scope

### In Scope
- Declarative 6-field contract for stack plugins and canonical `vibe.toml` configuration schema.
- External tool runner normalizing `0`/`1`/`2` exit codes and `--stage fast|full` filtering.

### Out of Scope
- Dynamic external plugin discovery via `importlib.metadata.entry_points` (deferred until `>= 3` stack packs prove static bundled manifests insufficient).
- Imposing source directory conventions (`src/`, `cmd/`, `crates/`) in core.

## Contract

- **Layout neutrality:** Core MUST NEVER assume or require any fixed source directory layout (`src/`, `app/`, `cmd/`, `crates/`).
- **6 declarative stack pack fields:** Every bundled stack pack MUST define:
  1. `detect`: marker files/signals identifying the stack.
  2. `prerequisites`: required external executables checked by `vibe doctor` and `vibe add`.
  3. `rule_snippet`: concise agent instructions template written under `docs/rules/<stack>.md` (`<= 50` lines).
  4. `templates`: optional stack config templates scaffolded only when absent (e.g., `tach.toml`).
  5. `guard_patterns`: protected config globs contributed to [config-protection](../gates/config-protection.md) and suppression patterns contributed to [floor-guard](../gates/floor-guard.md).
  6. `gates[]`: `fast` and `full` commands whose non-zero tool errors/missing executables map deterministically to exit `1` (violations) or `2` (missing tool/config error with install hint).
- **Canonical `vibe.toml` schema:**
  ```toml
  version = 1

  [repo]
  router_max_lines = 200
  router_max_bytes = 20000

  [gates]
  enabled = ["doc-check", "safety-scan", "floor-guard", "config-protection", "custom-checks"]
  protected_configs = ["vibe.toml", ".githooks/*"]

  [stacks.python]
  enabled = true
  fast_commands = [
    { id = "ruff", cmd = ["ruff", "check", "."] },
    { id = "tach", cmd = ["tach", "check"] },
  ]
  full_commands = [
    { id = "pyright", cmd = ["pyright"] },
    { id = "pytest", cmd = ["pytest", "-q"] },
  ]
  ```

## Invariants & Failure Modes

- All external stack commands MUST run via `shell=False` and UTF-8 stream handling per [Runtime Safety](../core/runtime-safety.md).
- Unknown `[stacks.<name>]`, unknown CLI `<stack>` in `vibe add`, malformed `vibe.toml`, or missing prerequisite executable MUST exit `2` with an actionable fix hint (never silently skipped as `0`).

## Verification Matrix

| Case | Input / Scenario | Expected Exit | Expected Behavior |
| :--- | :--- | :---: | :--- |
| Good | Valid `vibe.toml` running enabled `fast_commands` / `full_commands` | `0` | Executes commands and passes |
| Bad | Enabled tool detects real lint/type/test/boundary violation | `1` | Surfaces `[FAIL] <id>` cleanly |
| Error | Unknown stack pack, malformed `vibe.toml`, or missing binary | `2` | Emits `[ERR]` with install/config fix hint |

## Acceptance Criteria

- [ ] `vibe.toml` schema parser and plugin contract reject malformed configs and unknown stacks with exit `2`.
- [ ] External runner unit tests verify `0`/`1`/`2` normalization and `shell=False` execution across Windows and POSIX.
