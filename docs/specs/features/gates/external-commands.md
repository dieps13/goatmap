# SPEC: External Commands & vibe.toml Schema

- **Status:** Accepted
- **Release:** [v0.1](../../releases/v0-1.md)
- **ADR:** [Context-First Plug-In & Adapt Architecture](../../../decisions/2026-12-20-context-first-adapter-architecture.md)

## Scope

### In Scope
- Canonical `vibe.toml` configuration schema (`[repo]`, `[paths]`, `[gates]`, `[commands]`).
- Language-agnostic external command runner inside `vibe.gates` executing `[commands].fast` and `[commands].full`.
- Deterministic `0`/`1`/`2` exit-code normalization and missing-executable detection.

### Out of Scope
- Language-specific stack plugins, `vibe add <stack>`, or bundled linter configs.
- Language intelligence (handled by LSP, MCP, Skills, and repository-native tools).
- Installing external tools or managing virtual environments automatically.

## Contract

- **Layout neutrality:** Core MUST NEVER assume or require any fixed source directory layout (`src/`, `app/`, `cmd/`, `crates/`).
- **Canonical `vibe.toml` schema:**
  ```toml
  version = 1

  [repo]
  router_max_lines = 200
  router_max_bytes = 20000

  [paths]
  routers = ["AGENTS.md", "RULES.md", "INDEX.md", "docs/rfcs/README.md"]
  decisions_dir = "docs/decisions"
  specs_dir = "docs/specs"
  rfcs_dir = "docs/rfcs"

  [gates]
  enabled = ["doc-check", "safety-scan", "floor-guard", "config-protection", "custom-checks"]
  protected_configs = ["vibe.toml", ".githooks/*"]
  floor_patterns = []

  [commands]
  fast = [
    # { id = "ruff", cmd = ["ruff", "check", "."] },
  ]
  full = [
    # { id = "pytest", cmd = ["pytest", "-q"] },
  ]
  ```
- **Optional `[paths]` values:** Setting `decisions_dir`, `specs_dir`, or `rfcs_dir` to `""` disables that check cleanly (`None`). Relative paths containing `..`, backslashes, or absolute prefixes MUST fail closed with exit `2`.
- **Stage filtering:**
  - `--stage fast` executes enabled `fast` core gates plus `[commands].fast`.
  - `--stage full` executes enabled `fast` + `full` core gates plus `[commands].fast` and `[commands].full`.
- **Execution & exit normalization:**
  - Every command runs via `subprocess.run(cmd, cwd=repo_root, shell=False, capture_output=True, text=True, encoding="utf-8", errors="replace")` (never `shell=True`).
  - Command exit `0` maps to `pass` (`0`), exit `1` maps to `fail` (`1`), and missing executable, timeout, OS error, or other non-zero error exit maps to `error` (`2`) with an actionable install or config fix hint.

## Invariants & Failure Modes

- Legacy `[stacks]` tables in `vibe.toml` MUST be rejected with exit `2` and a migration hint pointing to `[commands]`.
- Malformed `vibe.toml`, empty command lists, invalid `[paths]`, or missing executables MUST fail closed with exit `2` (never silently skipped as `0`).

## Verification Matrix

| Case | Input / Scenario | Expected Exit | Expected Behavior |
| :--- | :--- | :---: | :--- |
| Good | Valid `vibe.toml` running configured `[commands].fast` / `full` | `0` | Executes commands with `shell=False` and passes |
| Good | `decisions_dir = ""` or absent optional docs dir | `0` | Disables or skips optional directory checks cleanly |
| Bad | Configured command exits `1` on real violation | `1` | Surfaces `[FAIL] <id>` cleanly |
| Error | Legacy `[stacks]`, malformed `vibe.toml`, invalid `[paths]`, or missing binary | `2` | Emits `[ERR]` with migration/config/install fix hint |

## Acceptance Criteria

- [ ] `vibe.toml` parser rejects legacy `[stacks]`, malformed syntax, and invalid `[paths]` / `[commands]` with exit `2`.
- [ ] External command runner tests verify `0`/`1`/`2` normalization, stage filtering, missing-binary exit `2`, and `shell=False` execution across Windows and POSIX.
