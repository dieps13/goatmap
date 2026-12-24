# Config & Checks Reference

All configuration lives in `vibe/config.toml` using schema `version = 2` (extended in `0.3.0` with `profile`, `mode`, `reviewer`, and optional `[works]`). Malformed TOML, wrong schema versions, invalid enum values, invalid types, duplicate command IDs, or IDs colliding with built-in checks fail closed with exit `2`.

## `vibe/config.toml` Schema (`version = 2`)

```toml
version = 2
profile = "prod"
mode = "guided"
reviewer = "both"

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

# Optional track overrides (defaults follow profile)
[works]
plan_tracks = ["build"]
log_tracks = ["debug"]
lab_tracks = []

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
| `profile` | `str` | `"prod"` | Domain profile: `"prod"` or `"lab"` |
| `mode` | `str` | `"guided"` | Control mode: `"cruise"`, `"guided"`, or `"strict"` |
| `reviewer` | `str` | `"both"` (`"agent"` in `cruise`) | Reviewer policy: `"human"`, `"agent"`, or `"both"` |
| `budgets.agents_max_lines` | positive `int` | `80` | Max lines for `AGENTS.md` |
| `budgets.rules_max_lines` | positive `int` | `100` | Max lines for `vibe/RULES.md` |
| `budgets.process_max_lines` | positive `int` | `120` | Max lines for `vibe/PROCESS.md` |
| `budgets.terms_max_lines` | positive `int` | `100` | Max lines for `vibe/TERMS.md` |
| `budgets.max_bytes` | positive `int` | `20000` | Max UTF-8 byte size for each budgeted core doc |
| `dag.enforce` | `bool` | `true` | Enable profile-driven one-way Markdown DAG and DFS cycle enforcement |
| `protected.files` | `list[str]` | `["vibe/config.toml", "vibe/RULES.md", ".githooks/*"]` | Case-insensitive glob patterns guarded by `protected-files` (`strict` adds `vibe/PROCESS.md`) |
| `tmp.ttl_days` | non-negative `int` | `7` | Retention days for `vibe/tmp/` entries (`0` disables pruning) |
| `works.plan_tracks` | `list[str]` | `prod`: `["build"]`; `lab`: `["lab", "deliver"]` | Plan-driven tracks (`plan.md` + `runs/*.md`) |
| `works.log_tracks` | `list[str]` | `prod`: `["debug"]`; `lab`: `["survey"]` | Log-driven tracks (`issue.md` or `topic.md` + `notes/*.md`) |
| `works.lab_tracks` | `list[str]` | `prod`: `[]`; `lab`: `["lab"]` | Subset of `plan_tracks` accepting `confirmed`/`disproved`/`inconclusive` |
| `commands.fast` | `list[table]` | `[]` | Commands run in both `vibe check --fast` and `vibe check` |
| `commands.full` | `list[table]` | `[]` | Commands run only in full `vibe check` (or via `--only <id>`) |
| `commands.*[].id` | non-empty `str` | required | Unique check ID; must not collide with the 5 core check IDs |
| `commands.*[].cmd` | `list[str]` | required | Executable and argument array run with `shell=False` |
| `commands.*[].timeout` | positive `int`/`float` | `300.0` | Per-command timeout in seconds (process tree killed on expiry) |

## The 5 Core Checks

| Check ID | Runs In `--fast` | Runs In Full | Purpose |
| :--- | :---: | :---: | :--- |
| `markdown-dag` | Yes | Yes | Validates relative `.md` links, anchors, unclosed fences, `prod`/`lab` one-way DAG maps, DFS cycle detection, budgets, RFC no-`Status:`, ADR `## Decision`, feature spec `## Acceptance Criteria`, `protocol-missing-section` (per protocol folder), `lit-missing-section`, and `dag-refs-pdf-link` (excludes `vibe/tmp/` and `vibe/refs/pdfs/`) |
| `tmp-guard` | Yes | Yes | Enforces strict `vibe/tmp/logs/*.log` and `vibe/tmp/cache/*.json` whitelist, flags foreign files/dirs/hardlinks (`tmp-foreign-file`), and prunes expired whitelisted files older than `tmp.ttl_days` |
| `safety` | Yes | Yes | Scans tracked, non-ignored, and `vibe/` files (excluding `vibe/tmp/`; skipping full-body scan of `vibe/refs/pdfs/` while probing header prefix) for sensitive filenames, secret patterns, and hidden/bidi Unicode without echoing secret values |
| `protected-files` | Yes | Yes | Fails on git `M`, `D`, `R`, or `T` changes matching `protected.files` unless `--allow-protected` or `VIBE_ALLOW_PROTECTED=1` is set |
| `tools-checks` | No | Yes | Discovers and runs repository-specific scripts under `vibe/tools/checks/*.py` sequentially with `shell=False`, path containment, and a 30s default timeout |

## `lab` Profile DAG Table

Shared edges (`README`, `AGENTS`, `PROCESS`, `RULES`, `TERMS`, `STDS`, `RFC_OPEN`, `RFC_PROMOTED`, `RFC_REJECTED`, `OTHER`) stay identical to `prod`. Domain edges in `lab` mode:

| Source Category | Path | Allowed Targets |
| :--- | :--- | :--- |
| `WORKS` | `vibe/works/` | `PROTOCOL`, `ADR`, `LIT_SURVEY`, `LIT_PAPER`, `STDS`, same work item |
| `PROTOCOL` | `vibe/docs/protocol/` | `PROTOCOL`, `ADR`, `LIT_SURVEY`, `LIT_PAPER`, `STDS` |
| `ADR` | `vibe/docs/adrs/` | `ADR` (older or same-day acyclic), `LIT_SURVEY`, `LIT_PAPER`, `RFC_PROMOTED` |
| `LIT_SURVEY` | `vibe/docs/lit/surveys/` | `LIT_SURVEY`, `LIT_PAPER` |
| `LIT_PAPER` | `vibe/docs/lit/papers/` | None (leaf) |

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
