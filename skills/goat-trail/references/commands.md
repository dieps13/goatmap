# Goatmap CLI Reference (`baa 0.6.0`)

## Install

Install from PyPI, GitHub, or a local clone (Python `>= 3.11`, zero runtime dependencies):

```sh
pip install goatmap
pip install git+https://github.com/dieps13/goatmap.git
pip install -e .
```

Verify availability:

```sh
baa --version
```

## Global Flags

- `-C <dir>`, `--directory <dir>`: run as if started in `<dir>`.
- `--json`: emit a single ASCII JSON object.
- `--debug`: print Python tracebacks on errors.
- `--version`: print CLI name and version (`0.6.0`) and exit `0`.

## Subcommands

| Command | Flags | Purpose |
| :--- | :--- | :--- |
| `baa init` | `--profile {prod,lab,rnd}`, `--with <caps>`, `--mode {cruise,guided,strict}`, `--reviewer {human,agent,both}`, `--protect-main`, `--protect-after-tag <glob>`, `--local`, `--dry-run`, `--force` | Scaffold `goat/` (and root `literature/` when `literature` is enabled, or `goat/literature/` with `--local`), composed `LAWS.md`/`TRAIL.md`, `goat/config.toml`, and `.githooks/pre-commit`. |
| `baa status` | `--all`, `--map` | Read-only health check showing active `profile`/`mode`/`reviewer`/`capabilities`, derived `goat/tracks/` states, git summary, and optional symbol map. |
| `baa check` | `--fast`, `--only <id>`, `--allow-protected`, `--allow-main` | Run the 7 core checks (`markdown-dag`, `camp-guard`, `safety`, `protected-files`, `tracks-health`, `branch-guard`, `gear-checks`) plus `[commands]` (`--fast` skips `gear-checks` and `[commands].full`). |

## Exit Codes and Overrides

- `0`: pass (or skip with no blocking findings).
- `1`: blocking check or contract violation.
- `2`: tool, config, safety, or invocation error (never mask `2` as `0`).
- `GOAT_ALLOW_PROTECTED=1`: environment equivalent to `--allow-protected`; require explicit human approval before setting it.
- `GOAT_ALLOW_MAIN=1`: environment equivalent to `--allow-main`; require explicit human approval before setting it when `[git].protect_branches` is active.
