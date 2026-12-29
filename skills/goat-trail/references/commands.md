# Goatmap CLI Reference (`0.7.0`)

## Install and Run

Run directly from the Goatmap plugin repository with Python `>= 3.11` (zero runtime dependencies, no `pip` or PyPI required):

```sh
python "<skill-dir>/scripts/baa.py" --version
python "<skill-dir>/scripts/baa.py" -C "<repo>" status
python "<skill-dir>/scripts/baa.py" -C "<repo>" check
```

For GitHub Actions CI without installing packages:

```yaml
- uses: dieps13/goatmap@v0.7.0
```

Optional standalone CLI install from GitHub or a local clone:

```sh
uvx --from git+https://github.com/dieps13/goatmap.git baa --version
pip install git+https://github.com/dieps13/goatmap.git
pip install -e .
```

## Global Flags

- `-C <dir>`, `--directory <dir>`: run as if started in `<dir>`.
- `--json`: emit a single ASCII JSON object.
- `--debug`: print Python tracebacks on errors.
- `--version`: print CLI name and version (`0.7.0`) and exit `0`.

## Subcommands

| Command | Flags | Purpose |
| :--- | :--- | :--- |
| `baa init` | `--profile {prod,lab,rnd}`, `--with <caps>`, `--mode {cruise,guided,strict}`, `--reviewer {human,agent,both}`, `--hooks`, `--protect-main`, `--protect-after-tag <glob>`, `--local`, `--dry-run`, `--force` | Scaffold `goat/` (and root `literature/` when `literature` is enabled, or `goat/literature/` with `--local`), composed `LAWS.md`/`TRAIL.md`, `goat/config.toml`, and optional `.githooks/pre-commit` (`--hooks`). |
| `baa status` | `--all`, `--map` | Read-only health check showing active `profile`/`mode`/`reviewer`/`capabilities`, derived `goat/tracks/` states, git summary, and optional symbol map. |
| `baa check` | `--fast`, `--only <id>`, `--allow-protected`, `--allow-main`, `--record <track>`, `--actor <name>` | Run the 7 core checks (`markdown-dag`, `camp-guard`, `safety`, `protected-files`, `tracks-health`, `branch-guard`, `gear-checks`) plus `[commands]` (`--fast` skips `gear-checks` and `[commands].full`; `--record` writes a verified receipt under `runs/` on full checks only). |

## Exit Codes and Overrides

- `0`: pass (or skip with no blocking findings).
- `1`: blocking check or contract violation.
- `2`: tool, config, safety, or invocation error (never mask `2` as `0`).
- `GOAT_ALLOW_PROTECTED=1`: environment equivalent to `--allow-protected`; require explicit human approval before setting it.
- `GOAT_ALLOW_MAIN=1`: environment equivalent to `--allow-main`; require explicit human approval before setting it when `[git].protect_branches` is active.
