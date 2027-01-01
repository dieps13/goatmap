# Show Me The Goat Launcher Reference (`0.9.0`)

## Run via Plugin or GitHub Action

Run directly from the plugin repository with Python `>= 3.11` (zero runtime dependencies, no PyPI or package install required):

```sh
python "<skill-dir>/scripts/baa.py" --version
python "<skill-dir>/scripts/baa.py" -C "<repo>" status
python "<skill-dir>/scripts/baa.py" -C "<repo>" check
```

For GitHub Actions CI:

```yaml
- uses: actions/checkout@v4
  with:
    fetch-depth: 0
- uses: dieps13/show-me-the-goat@v0.9.0
```

## Global Flags

- `-C <dir>`, `--directory <dir>`: run as if started in `<dir>`.
- `--json`: emit a single ASCII JSON object.
- `--debug`: print Python tracebacks on errors.
- `--version`: print CLI name and version (`0.9.0`) and exit `0`.

## Subcommands

| Command | Flags | Purpose |
| :--- | :--- | :--- |
| `baa init` | `--with <caps>`, `--mode {cruise,guided,strict}`, `--reviewer {human,agent,both}`, `--protect-main`, `--protect-after-tag <glob>`, `--local`, `--dry-run`, `--force` | Scaffold `goat/` (and root `literature/` when `literature` is enabled, or `goat/literature/` with `--local`), minimal `goat/config.toml`, and rendered `LAWS.md`/`TRAIL.md`. `--with` accepts comma-separated `specs,briefs,literature` or `none` (default: `specs`). |
| `baa status` | `--all`, `--map` | Read-only health check showing enabled `capabilities`, derived `goat/tracks/` states, git summary, and optional symbol map. |
| `baa check` | `--fast`, `--only <id>`, `--base <ref>`, `--allow-protected`, `--allow-main`, `--record <track>`, `--actor <name>` | Run the 7 core checks (`markdown-dag`, `camp-guard`, `safety`, `protected-files`, `tracks-health`, `branch-guard`, `gear-checks`) plus `[commands]` (`--fast` skips `gear-checks` and `[commands].full`; `--base` diffs against merge-base of `<ref>` and `HEAD` for `protected-files`, `tracks-health`, and `gear-checks` via `GOAT_BASE_REF`; `--record` writes a verified receipt under `runs/` on full checks only). |

## Exit Codes and Overrides

- `0`: pass (or skip with no blocking findings).
- `1`: blocking check or contract violation.
- `2`: tool, config, safety, or invocation error (never mask `2` as `0`).
- `GOAT_ALLOW_PROTECTED=1`: environment equivalent to `--allow-protected`; require explicit human approval before setting it.
- `GOAT_ALLOW_MAIN=1`: environment equivalent to `--allow-main`; require explicit human approval before setting it when `[git].protect_branches` is active.
- `GOAT_ACTOR`: default actor label for `--record` when `--actor` is omitted (falls back to slugified `git config user.name`, then `agent`; invalid explicit/env values exit `2`).
- `GOAT_BASE_REF`: environment equivalent to `--base <ref>` for `baa check` (and passed automatically to `goat/gear/*.py` when `--base <ref>` is set).
