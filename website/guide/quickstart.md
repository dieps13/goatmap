# Quickstart

Attach Vibe (`0.3.0`) to any Git repository in a few minutes without adding runtime dependencies to your project.

## Requirements

- Python `>= 3.11`
- Git available on `PATH`
- Windows PowerShell 5.1, macOS, or Linux

## 1. Install Vibe

Clone from GitHub and install editable:

```powershell
git clone https://github.com/dieps13/vibe.git
python -m pip install -e ./vibe
vibe --version
```

The package distribution name is `vibe-harness`, and the CLI command is `vibe`. Runtime dependencies: `0` (stdlib only).

## 2. Initialize a Repository

Choose a domain profile (`prod` or `lab`), control mode (`cruise`, `guided`, or `strict`), and reviewer (`human`, `agent`, or `both`):

```powershell
# Default: prod profile, guided mode (2-Gate), both reviewers
vibe init

# Research or applied R&D repository
vibe init --profile lab --mode guided --reviewer both

# Fast outcome-first vibe coding (safety floor intact, human-approved commits)
vibe init --mode cruise --reviewer agent

# Strict governance locks with expanded protected files
vibe init --mode strict --reviewer both

# Local only: scaffold strictly inside vibe/ and add vibe/ to .git/info/exclude
vibe init --local

# Preview every planned action without touching disk or git config
vibe init --dry-run

# Overwrite existing files or replace conflicting git core.hooksPath
vibe init --force
```

Default `vibe init` updates only the managed `<!-- vibe:start -->` / `<!-- vibe:end -->` fence in `AGENTS.md` and configures `git config core.hooksPath .githooks` when no conflicting hook exists. Use `--local` when you want zero tracked file changes in a shared repo.

## 3. Resulting Layouts (`prod` vs `lab`)

Both profiles share `README.md`, `AGENTS.md`, `.githooks/pre-commit`, `vibe/{.gitignore,config.toml,RULES.md,PROCESS.md,TERMS.md}`, `vibe/docs/{stds,adrs,rfcs/{open,promoted,rejected}}/`, `vibe/tools/checks/`, and `vibe/tmp/{logs,cache}/`.

```text
prod (default):                     lab (research & R&D):
vibe/                               vibe/
|-- docs/                           |-- docs/
|   |-- specs/                      |   |-- protocol/
|   |   |-- releases/               |   `-- lit/
|   |   `-- features/               |       |-- surveys/
|   |-- stds/ adrs/ rfcs/           |       `-- papers/    # leaf notes
`-- works/                          |   |-- stds/ adrs/ rfcs/
    |-- build/                      |-- refs/
    `-- debug/                      |   |-- sources.bib    # tracked registry
                                    |   `-- pdfs/          # gitignored
                                    `-- works/
                                        |-- survey/        # topic.md + notes/
                                        |-- lab/           # plan.md + runs/
                                        `-- deliver/       # plan.md + runs/
```

For `lab` repositories outside `vibe/`, Vibe recommends separating `src/<pkg>/` (tested core), `labs/` (disposable sandboxes with one-way `labs/ -> src/`), `configs/`, `data/{raw,processed}/` (read-only `raw/` plus tracked `data/manifest.json`), `artifacts/` (gitignored outputs), and optional `paper/`.

## 4. Configure `vibe/config.toml`

Set `profile`, `mode`, `reviewer`, optional `[works]`, and native tool `[commands]` (default timeout `300` seconds):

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

Vibe executes every command with `shell=False` and maps exit `0` to pass, exit `1` to fail, and timeouts or other exit codes to error. Copy-paste templates for Python, TypeScript, Go, Rust, and `lab` live in [Languages & Custom Checks](../recipes/index.md).

## 5. Inspect Status and Run Checks

```powershell
# Inspect active profile/mode/reviewer, core docs, hooks, tmp-guard, works, and git
vibe status

# Include a deterministic codebase symbol map (nonce-fenced, 2048-byte default budget)
vibe status --map

# Run fast pre-commit checks (skips tools-checks and [commands].full)
vibe check --fast

# Run all 5 core checks plus [commands].fast and [commands].full
vibe check
```

Add `--json` for single-object ASCII JSON output in CI or agent harnesses. Exit codes are strict: `0` pass, `1` blocking violation, `2` error.

## Next Steps

- Learn the 2-axis model, DAG maps, and `lab` outcomes in [Core Concepts](./concepts.md).
- Browse every command and flag in the [CLI Reference](../reference/cli.md).
- Read the full `vibe/config.toml` schema and 5 core checks in [Config & Checks](../reference/gates.md).
