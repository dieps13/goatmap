# Config & Checks Reference

All configuration lives in `vibe/config.toml` using schema `version = 2`. Malformed TOML, wrong schema versions, invalid types, duplicate command IDs, or IDs colliding with built-in checks fail closed with exit `2`.

## `vibe/config.toml` Schema (`version = 2`)

```toml
version = 2

[budgets]
agents_max_lines = 80
rules_max_lines = 100
process_max_lines = 120
terms_max_lines = 100
max_bytes = 20000

[dag]
enforce = true

[protected]
files = ["vibe/config.toml", "vibe/RULES.md", ".githooks/*"]

[tmp]
ttl_days = 7

[commands]
fast = [
  { id = "lint", cmd = ["ruff", "check", "."], timeout = 60 },
]
full = [
  { id = "tests", cmd = ["pytest", "-q"], timeout = 600 },
]
```

## Configuration Keys

| Section / Key | Type | Default | Description |
| :--- | :---: | :---: | :--- |
| `version` | `int` | `2` | Required schema version (`2` exact) |
| `budgets.agents_max_lines` | positive `int` | `80` | Max lines for `AGENTS.md` |
| `budgets.rules_max_lines` | positive `int` | `100` | Max lines for `vibe/RULES.md` |
| `budgets.process_max_lines` | positive `int` | `120` | Max lines for `vibe/PROCESS.md` |
| `budgets.terms_max_lines` | positive `int` | `100` | Max lines for `vibe/TERMS.md` |
| `budgets.max_bytes` | positive `int` | `20000` | Max UTF-8 byte size for each budgeted core doc |
| `dag.enforce` | `bool` | `true` | Enable 5-layer one-way Markdown DAG and DFS cycle enforcement |
| `protected.files` | `list[str]` | `["vibe/config.toml", "vibe/RULES.md", ".githooks/*"]` | Case-insensitive glob patterns guarded by `protected-files` |
| `tmp.ttl_days` | non-negative `int` | `7` | Retention days for `vibe/tmp/` entries (`0` disables pruning) |
| `commands.fast` | `list[table]` | `[]` | Commands run in both `vibe check --fast` and `vibe check` |
| `commands.full` | `list[table]` | `[]` | Commands run only in full `vibe check` (or via `--only <id>`) |
| `commands.*[].id` | non-empty `str` | required | Unique check ID; must not collide with the 5 core check IDs |
| `commands.*[].cmd` | `list[str]` | required | Executable and argument array run with `shell=False` |
| `commands.*[].timeout` | positive `int`/`float` | `300.0` | Per-command timeout in seconds (process tree killed on expiry) |

## The 5 Core Checks

| Check ID | Runs In `--fast` | Runs In Full | Purpose |
| :--- | :---: | :---: | :--- |
| `markdown-dag` | Yes | Yes | Validates relative `.md` links, heading anchors, unclosed fences, 5-layer one-way DAG, DFS cycle detection, core file line/byte budgets, RFC no-`Status:` rule, ADR `## Decision`, and feature spec `## Acceptance Criteria` |
| `tmp-guard` | Yes | Yes | Enforces strict `vibe/tmp/logs/*.log` and `vibe/tmp/cache/*.json` whitelist, flags foreign files/dirs/hardlinks (`tmp-foreign-file`), and prunes expired whitelisted files older than `tmp.ttl_days` |
| `safety` | Yes | Yes | Scans tracked, non-ignored, and `vibe/` files (excluding `vibe/tmp/`) for sensitive filenames (`.env`, `.env.*` except `.env.example`, `*.pem`, `*.key`), secret patterns (AWS keys, GitHub tokens, private keys, JWT, API tokens), and hidden/bidirectional Unicode without echoing secret values |
| `protected-files` | Yes | Yes | Fails on git `M`, `D`, `R`, or `T` changes matching `protected.files` unless `--allow-protected` or `VIBE_ALLOW_PROTECTED=1` is set |
| `tools-checks` | No | Yes | Discovers and runs repository-specific scripts under `vibe/tools/checks/*.py` sequentially with `shell=False`, path containment, and a 30s default timeout |

## Configured `[commands]`

After the core checks, `vibe check` runs configured commands sequentially:

- `vibe check --fast` runs `commands.fast`.
- `vibe check` runs `commands.fast` followed by `commands.full`.
- `vibe check --only <id>` runs a single core check or configured command regardless of stage.

Outcome normalization:

- Exit `0`: `pass`
- Exit `1`: `fail` (blocking violation, shows sanitized first output line)
- Missing executable, timeout, or any other exit code: `error` (exit `2`)

## See Also

- [Languages & Custom Checks](../recipes/index.md)
