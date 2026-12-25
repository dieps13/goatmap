# GoatMap CLI Reference (`gmap 0.4.0`)

## Install

Install from GitHub or a local clone (Python `>= 3.11`, zero runtime dependencies):

```sh
pip install git+https://github.com/dieps13/goat-map.git
pip install -e .
```

Verify availability:

```sh
gmap --version
```

## Global Flags

- `-C <dir>`, `--directory <dir>`: run as if started in `<dir>`.
- `--json`: emit a single ASCII JSON object.
- `--debug`: print Python tracebacks on errors.
- `--version`: print CLI name and version (`0.4.0`) and exit `0`.

## Subcommands

| Command | Flags | Purpose |
| :--- | :--- | :--- |
| `gmap init` | `--profile {prod,lab}`, `--mode {cruise,guided,strict}`, `--reviewer {human,agent,both}`, `--local`, `--dry-run`, `--force` | Scaffold `goat/` (and root `literature/` for `lab`, or `goat/literature/` with `--local`), composed `LAWS.md`/`TRAIL.md`, `goat/config.toml`, and `.githooks/pre-commit`. |
| `gmap status` | `--all`, `--map` | Read-only health check showing active `profile`/`mode`/`reviewer`, derived `goat/tracks/` states, git summary, and optional symbol map. |
| `gmap check` | `--fast`, `--only <id>`, `--allow-protected` | Run the 5 core checks (`markdown-dag`, `camp-guard`, `safety`, `protected-files`, `gear-checks`) plus `[commands]` (`--fast` skips `gear-checks` and `[commands].full`). |

## Exit Codes and Overrides

- `0`: pass (or skip with no blocking findings).
- `1`: blocking check or contract violation.
- `2`: tool, config, safety, or invocation error (never mask `2` as `0`).
- `GOAT_ALLOW_PROTECTED=1`: environment equivalent to `--allow-protected`; require explicit human approval before setting it.
