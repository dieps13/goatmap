# Config & Checks Reference

All configuration lives in `goat/config.toml` using schema `version = 2` (extended in `0.3.0` with `profile`, `mode`, `reviewer`, and optional `[tracks]`). Malformed TOML, wrong schema versions, invalid enum values, invalid types, duplicate command IDs, or IDs colliding with built-in checks fail closed with exit `2`.

## `goat/config.toml` Schema (`version = 2`)

```toml
version = 2
profile = "prod"
mode = "guided"
reviewer = "both"

[budgets]
agents_max_lines = 80
laws_max_lines = 100
trail_max_lines = 120
legend_max_lines = 100
max_bytes = 20000

[dag]
enforce = true

[protected]
files = ["goat/config.toml", "goat/LAWS.md", ".githooks/*"]

[camp]
ttl_days = 7

# Optional track overrides (defaults follow profile)
[tracks]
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
| `budgets.laws_max_lines` | positive `int` | `100` | Max lines for `LAWS.md` (or `goat/LAWS.md` in `--local`) |
| `budgets.trail_max_lines` | positive `int` | `120` | Max lines for `TRAIL.md` (or `goat/TRAIL.md` in `--local`) |
| `budgets.legend_max_lines` | positive `int` | `100` | Max lines for `LEGEND.md` (or `goat/LEGEND.md` in `--local`) |
| `budgets.max_bytes` | positive `int` | `20000` | Max UTF-8 byte size for each budgeted core doc |
| `dag.enforce` | `bool` | `true` | Enable profile-driven one-way Markdown DAG and DFS cycle enforcement |
| `protected.files` | `list[str]` | `["goat/config.toml", "goat/LAWS.md", ".githooks/*"]` | Case-insensitive glob patterns guarded by `protected-files` (`strict` adds `TRAIL.md`; `--local` uses `goat/` prefix) |
| `camp.ttl_days` | non-negative `int` | `7` | Retention days for `goat/camp/` entries (`0` disables pruning) |
| `tracks.plan_tracks` | `list[str]` | `prod`: `["build"]`; `lab`: `["lab", "deliver"]` | Plan-driven tracks (`plan.md` + `runs/*.md`) |
| `tracks.log_tracks` | `list[str]` | `prod`: `["debug"]`; `lab`: `["survey"]` | Log-driven tracks (`issue.md` or `topic.md` + `notes/*.md`) |
| `tracks.lab_tracks` | `list[str]` | `prod`: `[]`; `lab`: `["lab"]` | Subset of `plan_tracks` accepting `confirmed`/`disproved`/`inconclusive` |
| `commands.fast` | `list[table]` | `[]` | Commands run in both `gmap check --fast` and `gmap check` |
| `commands.full` | `list[table]` | `[]` | Commands run only in full `gmap check` (or via `--only <id>`) |
| `commands.*[].id` | non-empty `str` | required | Unique check ID; must not collide with the 5 core check IDs |
| `commands.*[].cmd` | `list[str]` | required | Executable and argument array run with `shell=False` |
| `commands.*[].timeout` | positive `int`/`float` | `300.0` | Per-command timeout in seconds (process tree killed on expiry) |

## The 5 Core Checks

| Check ID | Runs In `--fast` | Runs In Full | Purpose |
| :--- | :---: | :---: | :--- |
| `markdown-dag` | Yes | Yes | Validates relative `.md` links, anchors, unclosed fences, `prod`/`lab` one-way DAG maps, DFS cycle detection, budgets, RFC no-`Status:`, ADR `## Decision`, feature spec `## Acceptance Criteria`, `brief-missing-section` (per brief folder), `finding-missing-section`, and `dag-lit-archive-link` (excludes `goat/camp/` and `literature/archive/`) |
| `camp-guard` | Yes | Yes | Enforces strict `goat/camp/logs/*.log` and `goat/camp/cache/*.json` whitelist, flags foreign files/dirs/hardlinks (`camp-foreign-file`), and prunes expired whitelisted files older than `camp.ttl_days` |
| `safety` | Yes | Yes | Scans tracked, non-ignored, and `goat/` files (excluding `goat/camp/`; skipping full-body scan of `literature/archive/` while probing header prefix) for sensitive filenames, secret patterns, and hidden/bidi Unicode without echoing secret values |
| `protected-files` | Yes | Yes | Fails on git `M`, `D`, `R`, or `T` changes matching `protected.files` unless `--allow-protected` or `GOAT_ALLOW_PROTECTED=1` is set |
| `gear-checks` | No | Yes | Discovers and runs repository-specific scripts under `goat/gear/*.py` sequentially with `shell=False`, path containment, and a 30s default timeout |

## `lab` Profile DAG Table

Shared edges (`README`, `AGENTS`, `TRAIL`, `LAWS`, `LEGEND`, `CRAFT`, `RFC_OPEN`, `RFC_PROMOTED`, `RFC_REJECTED`, `OTHER`) stay identical to `prod`. Domain edges in `lab` mode:

| Source Category | Path | Allowed Targets |
| :--- | :--- | :--- |
| `TRACKS` | `goat/tracks/` | `BRIEF`, `ADR`, `LIT_SURVEY`, `LIT_FINDING`, `CRAFT`, same work item |
| `BRIEF` | `goat/map/briefs/` | `BRIEF`, `ADR`, `LIT_SURVEY`, `LIT_FINDING`, `CRAFT` |
| `ADR` | `goat/map/adrs/` | `ADR` (older or same-day acyclic), `LIT_SURVEY`, `LIT_FINDING`, `RFC_PROMOTED` |
| `LIT_SURVEY` | `literature/surveys/` | `LIT_SURVEY`, `LIT_FINDING` |
| `LIT_FINDING` | `literature/findings/` | None (leaf) |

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
