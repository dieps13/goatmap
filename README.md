# Vibe

Markdown-first context governance and deterministic checks CLI (`0.3.0`).

Vibe keeps agent instructions, specs or lab briefs, ADRs, RFCs, work tracking, and deterministic verification inside one self-contained `vibe/` directory managed by a 3-command CLI (`init`, `status`, `check`).

It combines two orthogonal axes: domain profile (`prod` or `lab`) and control policy (`mode`: `cruise`, `guided`, `strict`; `reviewer`: `human`, `agent`, `both`).

## Repository Layout

| Path | Purpose |
| :--- | :--- |
| `src/vibe/` | Python `>= 3.11` stdlib-only package (`core`, `assets`, `gates`, `cli`) |
| `catalog/` | Opt-in standards playbooks (`stds/`) and reusable Python check scripts (`checks/`) |
| `tests/` | Unit and end-to-end tests (`pytest`) |
| `vibe/` | Repository governance Markdown DAG, `config.toml`, `works/`, and `tools/checks/` |
| `website/` | VitePress documentation site |

## Setup

Install editable with development tools into Python `>= 3.11`:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

## Quick Usage

```powershell
vibe init
vibe init --profile lab --mode guided
vibe init --local
vibe init --dry-run
vibe status
vibe status --all --map
vibe check --fast
vibe check
vibe check --only markdown-dag
```

Global flags: `-C <dir>`, `--json`, `--debug`, `--version`.
Exit codes: `0` pass, `1` blocking violation, `2` config, tool, or safety error.

Verification suite:

```powershell
.venv\Scripts\ruff.exe check .
.venv\Scripts\pyright.exe
.venv\Scripts\tach.exe check
.venv\Scripts\pytest.exe -q
.venv\Scripts\vibe.exe check
```

## For AI Agents

Start with [AGENTS.md](AGENTS.md). It routes to mandatory rules, process workflow, terminology, and on-demand specifications.
