# GoatMap

<p align="center"><img src="website/public/mascot.jpg" alt="GoatMap Mascot" width="200" /></p>

Markdown-first context governance and deterministic checks CLI (`0.4.0`).

Mountain goats cross steep, chaotic cliffs without slipping -- and leave a clear trail others can follow. **GoatMap** does the same for AI coding and research agents: turning messy context into one self-contained `goat/` directory (`LAWS.md`, `TRAIL.md`, `LEGEND.md`, `craft/`, `map/`, `tracks/`, `gear/`, `camp/`) managed by a 3-command CLI (`init`, `status`, `check`).

In `lab` mode, external research sources live at the repo root in `literature/` (`sources.bib`, gitignored `archive/`, distilled `findings/`, and `surveys/`), keeping original whitepapers separate from reusable takeaways.

It combines two orthogonal axes: domain profile (`prod` or `lab`) and control policy (`mode`: `cruise`, `guided`, `strict`; `reviewer`: `human`, `agent`, `both`).

## Repository Layout

| Path | Purpose |
| :--- | :--- |
| `src/goatmap/` | Python `>= 3.11` stdlib-only package (`core`, `assets`, `gates`, `cli`) |
| `catalog/` | Opt-in craft playbooks (`craft/`) and reusable Python check scripts (`checks/`) |
| `skills/` | Single-source agent skill (`skills/goat-map/SKILL.md`) plus thin plugin manifests |
| `tests/` | Unit and end-to-end tests (`pytest`) |
| `goat/` | `config.toml`, `LAWS.md`, `TRAIL.md`, `LEGEND.md`, `craft/`, `map/`, `tracks/`, `gear/`, and `camp/` |
| `website/` | VitePress documentation site |

## Setup

Install editable with development tools into Python `>= 3.11`:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

## Quick Usage

```powershell
gmap init
gmap init --profile lab --mode guided
gmap init --local
gmap init --dry-run
gmap status
gmap status --all --map
gmap check --fast
gmap check
gmap check --only markdown-dag
```

Global flags: `-C <dir>`, `--json`, `--debug`, `--version`.
Exit codes: `0` pass, `1` blocking violation, `2` config, tool, or safety error.

Verification suite:

```powershell
.venv\Scripts\ruff.exe check .
.venv\Scripts\pyright.exe
.venv\Scripts\tach.exe check
.venv\Scripts\pytest.exe -q
.venv\Scripts\gmap.exe check
```

## Use as Agent Skill / Plugin

Install the single-source `skills/goat-map/` skill so AI agents can bootstrap `goat/`, pick starter items from `catalog/craft/` and `catalog/checks/`, and run `gmap status` / `gmap check`:

| Client | Manifest / Skill Path |
| :--- | :--- |
| Claude Code | `.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json` |
| Codex | `.codex-plugin/plugin.json` |
| Cursor | `.cursor-plugin/plugin.json` |
| OpenCode | `opencode.json` (`"skills": ["./skills"]`) |
| Gemini CLI / Antigravity | `gemini-extension.json` (plus `skills/goat-map/SKILL.md`) |

All manifests share `./skills/` with zero duplicated prompt files. Install the `gmap` CLI separately with Python `>= 3.11` (`pip install git+https://github.com/dieps13/goat-map.git`).

## For AI Agents

Start with [AGENTS.md](AGENTS.md). It routes to mandatory laws, trail workflow, legend terminology, and on-demand maps.

## License

Released under the MIT License. See `LICENSE`.
