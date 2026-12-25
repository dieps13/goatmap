# Quickstart

Attach GoatMap (`0.4.0`) to any Git repository in a few minutes without adding runtime dependencies to your project.

## Requirements

- Python `>= 3.11`
- Git available on `PATH`
- Windows PowerShell 5.1, macOS, or Linux

## 1. Install GoatMap

Clone from GitHub and install editable:

```powershell
git clone https://github.com/dieps13/goat-map.git
python -m pip install -e ./goat-map
gmap --version
```

The package distribution name is `goat-map`, and the CLI command is `gmap`. Runtime dependencies: `0` (stdlib only).

## 2. Initialize a Repository

Choose a domain profile (`prod` or `lab`), control mode (`cruise`, `guided`, or `strict`), and reviewer (`human`, `agent`, or `both`):

```powershell
# Default: prod profile, guided mode (2-Gate), both reviewers
gmap init

# Research or applied R&D repository
gmap init --profile lab --mode guided --reviewer both

# Fast outcome-first vibe coding (safety floor intact, human-approved commits)
gmap init --mode cruise --reviewer agent

# Strict governance locks with expanded protected files
gmap init --mode strict --reviewer both

# Local only: scaffold strictly inside goat/ and add goat/ to .git/info/exclude
gmap init --local

# Preview every planned action without touching disk or git config
gmap init --dry-run

# Overwrite existing files or replace conflicting git core.hooksPath
gmap init --force
```

Default `gmap init` updates only the managed `<!-- goat:start -->` / `<!-- goat:end -->` fence in `AGENTS.md` and configures `git config core.hooksPath .githooks` when no conflicting hook exists. Use `--local` when you want zero tracked file changes in a shared repo.

## 3. Resulting Layouts (`prod` vs `lab`)

Both profiles share `README.md`, `AGENTS.md`, `.githooks/pre-commit`, `goat/{.gitignore,config.toml,LAWS.md,TRAIL.md,LEGEND.md}`, `goat/craft/_template.md`, `goat/map/{adrs,rfcs/{open,promoted,rejected}}/`, `goat/gear/`, and `goat/camp/{logs,cache}/`.

```text
prod (default):                     lab (research & R&D):
goat/                               goat/
|-- craft/                          |-- craft/
|-- map/                            |-- map/
|   |-- specs/                      |   |-- briefs/
|   |   |-- releases/               |   `-- adrs/ rfcs/
|   |   `-- features/               `-- tracks/
|   `-- adrs/ rfcs/                     |-- survey/        # topic.md + notes/
`-- tracks/                             |-- lab/           # plan.md + runs/
    |-- build/                          `-- deliver/       # plan.md + runs/
    `-- debug/                      literature/
                                        |-- sources.bib    # tracked registry
                                        |-- archive/       # gitignored originals
                                        |-- surveys/
                                        `-- findings/      # leaf notes
```

For `lab` repositories outside `goat/`, GoatMap recommends separating `src/<pkg>/` (tested core), `scripts/` (runnable Python drivers), `notebooks/` (`.ipynb` exploration/plotting, both one-way into `src/`), `configs/`, `data/{raw,processed}/` (read-only `raw/` plus tracked `data/manifest.json`), `artifacts/` (gitignored outputs), and optional `paper/`.

## 4. Configure `goat/config.toml`

Set `profile`, `mode`, `reviewer`, optional `[tracks]`, and native tool `[commands]` (default timeout `300` seconds):

```toml
version = 2
profile = "prod"
mode = "guided"
reviewer = "both"

[commands]
fast = [
  { id = "lint", cmd = ["ruff", "check", "."], timeout = 60 },
]
full = [
  { id = "typecheck", cmd = ["pyright"], timeout = 120 },
  { id = "tests", cmd = ["pytest", "-q"], timeout = 600 },
]
```

GoatMap executes every command with `shell=False` and maps exit `0` to pass, exit `1` to fail, and timeouts or other exit codes to error. Copy-paste templates for Python, TypeScript, Go, Rust, and `lab` live in [Languages & Custom Checks](../recipes/index.md).

## 5. Inspect Status and Run Checks

```powershell
# Inspect active profile/mode/reviewer, core docs, hooks, camp-guard, works, and git
gmap status

# Include a deterministic codebase symbol map (nonce-fenced, 2048-byte default budget)
gmap status --map

# Run fast pre-commit checks (skips gear-checks and [commands].full)
gmap check --fast

# Run all 5 core checks plus [commands].fast and [commands].full
gmap check
```

Add `--json` for single-object ASCII JSON output in CI or agent harnesses. Exit codes are strict: `0` pass, `1` blocking violation, `2` error.

## 6. Use as an Agent Skill / Plugin

Register this repository once so your AI client discovers `skills/goat-map/SKILL.md` and can copy starter playbooks and checks directly from `catalog/`:

| Client | Config / Manifest in This Repo |
| :--- | :--- |
| Claude Code | `.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json` |
| Codex | `.codex-plugin/plugin.json` |
| Cursor | `.cursor-plugin/plugin.json` |
| OpenCode | `opencode.json` (`"skills": ["./skills"]`) |
| Gemini CLI / Antigravity | `gemini-extension.json` (plus `skills/goat-map/SKILL.md`) |

Copy `skills/goat-map/` into your client's skills folder (such as `.agents/skills/` or `.opencode/skills/`) if your setup does not install plugins directly.

## Next Steps

- Learn the 2-axis model, DAG maps, and `lab` outcomes in [Core Concepts](./concepts.md).
- Browse every command and flag in the [CLI Reference](../reference/cli.md).
- Read the full `goat/config.toml` schema and 5 core checks in [Config & Checks](../reference/gates.md).
