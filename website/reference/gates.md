# Config & Checks Reference

All configuration lives in `goat/config.toml` using schema `version = 2` (extended in `0.3.0` with `profile`, `mode`, `reviewer`, and optional `[works]`). Malformed TOML, wrong schema versions, invalid enum values, invalid types, duplicate command IDs, or IDs colliding with built-in checks fail closed with exit `2`.

## `goat/config.toml` Schema (`version = 2`)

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
files = ["goat/config.toml", "goat/RULES.md", ".githooks/*"]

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
| `budgets.rules_max_lines` | positive `int` | `100` | Max lines for `goat/RULES.md` |
| `budgets.process_max_lines` | positive `int` | `120` | Max lines for `goat/PROCESS.md` |
| `budgets.terms_max_lines` | positive `int` | `100` | Max lines for `goat/TERMS.md` |
| `budgets.max_bytes` | positive `int` | `20000` | Max UTF-8 byte size for each budgeted core doc |
| `dag.enforce` | `bool` | `true` | Enable profile-driven one-way Markdown DAG and DFS cycle enforcement |
| `protected.files` | `list[str]` | `["goat/config.toml", "goat/RULES.md", ".githooks/*"]` | Case-insensitive glob patterns guarded by `protected-files` (`strict` adds `goat/PROCESS.md`) |
| `tmp.ttl_days` | non-negative `int` | `7` | Retention days for `goat/tmp/` entries (`0` disables pruning) |
| `works.plan_tracks` | `list[str]` | `prod`: `["build"]`; `lab`: `["lab", "deliver"]` | Plan-driven tracks (`plan.md` + `runs/*.md`) |
| `works.log_tracks` | `list[str]` | `prod`: `["debug"]`; `lab`: `["survey"]` | Log-driven tracks (`issue.md` or `topic.md` + `notes/*.md`) |
| `works.lab_tracks` | `list[str]` | `prod`: `[]`; `lab`: `["lab"]` | Subset of `plan_tracks` accepting `confirmed`/`disproved`/`inconclusive` |
| `commands.fast` | `list[table]` | `[]` | Commands run in both `gmap check --fast` and `gmap check` |
| `commands.full` | `list[table]` | `[]` | Commands run only in full `gmap check` (or via `--only <id>`) |
| `commands.*[].id` | non-empty `str` | required | Unique check ID; must not collide with the 5 core check IDs |
| `commands.*[].cmd` | `list[str]` | required | Executable and argument array run with `shell=False` |
| `commands.*[].timeout` | positive `int`/`float` | `300.0` | Per-command timeout in seconds (process tree killed on expiry) |

## The 5 Core Checks

| Check ID | Runs In `--fast` | Runs In Full | Purpose |
| :--- | :---: | :---: | :--- |
| `markdown-dag` | Yes | Yes | Validates relative `.md` links, anchors, unclosed fences, `prod`/`lab` one-way DAG maps, DFS cycle detection, budgets, RFC no-`Status:`, ADR `## Decision`, feature spec `## Acceptance Criteria`, `brief-missing-section` (per brief folder), `ref-missing-section`, and `dag-refs-pdf-link` (excludes `goat/tmp/` and `goat/refs/pdfs/`) |
| `tmp-guard` | Yes | Yes | Enforces strict `goat/tmp/logs/*.log` and `goat/tmp/cache/*.json` whitelist, flags foreign files/dirs/hardlinks (`tmp-foreign-file`), and prunes expired whitelisted files older than `tmp.ttl_days` |
| `safety` | Yes | Yes | Scans tracked, non-ignored, and `goat/` files (excluding `goat/tmp/`; skipping full-body scan of `goat/refs/pdfs/` while probing header prefix) for sensitive filenames, secret patterns, and hidden/bidi Unicode without echoing secret values |
| `protected-files` | Yes | Yes | Fails on git `M`, `D`, `R`, or `T` changes matching `protected.files` unless `--allow-protected` or `GOATMAP_ALLOW_PROTECTED=1` is set |
| `tools-checks` | No | Yes | Discovers and runs repository-specific scripts under `goat/tools/checks/*.py` sequentially with `shell=False`, path containment, and a 30s default timeout |

## `lab` Profile DAG Table

Shared edges (`README`, `AGENTS`, `PROCESS`, `RULES`, `TERMS`, `STDS`, `RFC_OPEN`, `RFC_PROMOTED`, `RFC_REJECTED`, `OTHER`) stay identical to `prod`. Domain edges in `lab` mode:

| Source Category | Path | Allowed Targets |
| :--- | :--- | :--- |
| `WORKS` | `goat/works/` | `BRIEF`, `ADR`, `REF_SURVEY`, `REF_PAPER`, `STDS`, same work item |
| `BRIEF` | `goat/docs/briefs/` | `BRIEF`, `ADR`, `REF_SURVEY`, `REF_PAPER`, `STDS` |
| `ADR` | `goat/docs/adrs/` | `ADR` (older or same-day acyclic), `REF_SURVEY`, `REF_PAPER`, `RFC_PROMOTED` |
| `REF_SURVEY` | `goat/refs/surveys/` | `REF_SURVEY`, `REF_PAPER` |
| `REF_PAPER` | `goat/refs/papers/` | None (leaf) |

## Configured `[commands]`

After the core checks, `gmap check` runs configured commands sequentially:

- `gmap check --fast` runs `commands.fast`.
- `gmap check` runs `commands.fast` followed by `commands.full`.
- `gmap check --only <id>` runs a single core check or configured command regardless of stage.

Outcome normalization:

- Exit `0`: `pass`
- Exit `1`: `fail` (blocking violation, shows sanitized first output line)
- Missing executable, timeout, or any other exit code: `error` (exit `2`)

## See Also

- [Languages & Custom Checks](../recipes/index.md)
