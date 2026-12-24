# Quickstart

Attach Vibe v2 (`0.2.0`) to any Git repository in a few minutes without adding dependencies to your project.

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

Run inside your target Git repository:

```powershell
# Default: README.md, managed AGENTS.md block, vibe/, and .githooks/pre-commit
vibe init

# Local only: scaffold strictly inside vibe/ and add vibe/ to .git/info/exclude
vibe init --local

# Preview every planned action without touching disk or git config
vibe init --dry-run

# Overwrite existing files or replace conflicting git core.hooksPath
vibe init --force
```

Default `vibe init` updates only the managed `<!-- vibe:start -->` / `<!-- vibe:end -->` fence in `AGENTS.md` and configures `git config core.hooksPath .githooks` when no conflicting hook exists. Use `--local` when you want zero tracked file changes in a shared repo.

## 3. Resulting `vibe/` Layout

```text
.
|-- README.md                       # Human entry point (omitted with --local)
|-- AGENTS.md                       # Static agent router (omitted with --local)
|-- .githooks/pre-commit            # Runs vibe check --fast (skipped in local mode)
`-- vibe/
    |-- .gitignore                  # Ignores tmp/
    |-- config.toml                 # version = 2 configuration
    |-- RULES.md                    # Protected hard laws
    |-- PROCESS.md                  # Working lifecycle and gates
    |-- TERMS.md                    # Shared vocabulary (leaf doc)
    |-- docs/
    |   |-- stds/                   # On-demand playbooks (leaf docs)
    |   |-- specs/
    |   |   |-- releases/           # Release scope indexes
    |   |   `-- features/           # Normative feature contracts
    |   |-- adrs/                   # Append-only architecture decisions
    |   `-- rfcs/
    |       |-- open/               # Quarantined proposals
    |       |-- promoted/           # Approved RFCs (leaf docs)
    |       `-- rejected/           # Declined RFCs (leaf docs)
    |-- works/
    |   |-- build/                  # plan.md + append-only runs/*.md
    |   `-- debug/                  # issue.md + append-only notes/*.md
    |-- tools/
    |   `-- checks/                 # Repo-specific *.py checks
    `-- tmp/
        |-- logs/                   # CLI-owned *.log only
        `-- cache/                  # CLI-owned *.json only
```

## 4. Configure `[commands]` in `vibe/config.toml`

Declare your native tools under `[commands]` with optional per-command `timeout` in seconds (default `300`):

```toml
version = 2

[commands]
fast = [
  { id = "lint", cmd = ["ruff", "check", "."], timeout = 60 },
]
full = [
  { id = "typecheck", cmd = ["pyright"], timeout = 120 },
  { id = "tests", cmd = ["pytest", "-q"], timeout = 600 },
]
```

Vibe executes every command with `shell=False` and maps exit `0` to pass, exit `1` to fail, and timeouts or other exit codes to error. Copy-paste templates for Python, TypeScript, Go, and Rust live in [Languages & Custom Checks](../recipes/index.md).

## 5. Inspect Status and Run Checks

```powershell
# Inspect config, core docs, hooks, tmp-guard, derived works, and git state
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

- Learn the Markdown DAG and 2-gate workflow in [Core Concepts](./concepts.md).
- Browse every command and flag in the [CLI Reference](../reference/cli.md).
- Read the full `vibe/config.toml` schema and 5 core checks in [Config & Checks](../reference/gates.md).
