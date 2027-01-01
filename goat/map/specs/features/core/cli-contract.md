# Feature Spec: CLI Contract

- **ADR:** [Multi-Member and Multi-Agent Concurrency Hardening](../../../adrs/2026-12-30-multi-member-and-agent-concurrency.md), [Pure Plugin-First Distribution and Composable Capabilities Config](../../../adrs/2026-12-30-pure-plugin-and-capabilities-config.md), [Leave a Trail and Recorded Checks](../../../adrs/2026-12-29-leave-a-trail-and-recorded-checks.md)
- **Standards:** [text-style.md](../../../../craft/text-style.md), [testing.md](../../../../craft/testing.md)

## Commands

Show Me The Goat exposes exactly 3 top-level subcommands invoked via the plugin launcher (`skills/goat-trail/scripts/baa.py`) by agents and GitHub Actions CI:

| Command | Flags | Purpose |
| :--- | :--- | :--- |
| `baa init` | `--with <caps>`, `--mode {cruise,guided,strict}`, `--reviewer {human,agent,both}`, `--protect-main`, `--protect-after-tag <glob>`, `--local`, `--dry-run`, `--force` | Scaffold composable capabilities (`specs,briefs,literature` or `none`; default `specs`), minimal `goat/config.toml`, and rendered `LAWS.md`/`TRAIL.md`. |
| `baa status` | `--all`, `--map` | Read-only health report showing enabled `capabilities`, derived `goat/tracks/` states, git summary, and optional symbol map. |
| `baa check` | `--fast`, `--only <id>`, `--base <ref>`, `--allow-protected`, `--allow-main`, `--record <track>`, `--actor <name>` | Run the 7 core checks and configured `[commands]` (`fast` skips `gear-checks` and `[commands].full`; `--base` diffs against merge-base of `<ref>` and `HEAD` for `protected-files`, `tracks-health`, and `gear-checks` via `GOAT_BASE_REF`; `--record` writes a verified receipt under `runs/` for full checks only). |

## Global Flags

- `-C <dir>`, `--directory <dir>`: run as if started in `<dir>`.
- `--json`: emit a single ASCII JSON object.
- `--debug`: print Python tracebacks on errors.
- `--version`: print CLI name and version (`0.9.0`) and exit `0`.

## Exit Codes and Output

- `0`: pass (or skip with no blocking findings).
- `1`: blocking check or contract violation.
- `2`: tool, config, safety, or invocation error (never masked as `0`).
- Reconfigure `sys.stdout` and `sys.stderr` to UTF-8 (`errors="replace"`) and emit ASCII status tags (`[PASS]`, `[FAIL]`, `[ERR]`, `[SKIP]`).
- Honor `GOAT_ALLOW_PROTECTED=1` identically to `--allow-protected`.
- Honor `GOAT_ALLOW_MAIN=1` identically to `--allow-main`.
- Honor `GOAT_ACTOR` as the default actor label for `--record` when `--actor` is omitted (falling back to slugified `git config user.name`, then `agent`; invalid explicit/env values exit `2`).
- Honor `GOAT_BASE_REF` as the environment equivalent to `--base <ref>` when `--base` is omitted, and pass `GOAT_BASE_REF=<ref>` to `goat/gear/*.py` whenever an effective base ref is set.

## Acceptance Criteria

- `build_parser()` exposes exactly `init`, `status`, and `check` with only the flags listed above.
- Invalid subcommands, removed flags, invalid enum values for `--mode`/`--reviewer`, invalid `--with` values, malformed `goat/config.toml`, and safety errors return exit `2`.
- Passing checks return exit `0`; blocking findings return exit `1`.
- `--json` emits valid ASCII JSON with strict exit code parity.
- `skills/goat-trail/scripts/baa.py` provides the sole zero-dependency launcher invoking `baa.cli:main` using bundled `../../../src/baa/`, exiting `2` with `[ERR]` and `fix:` when `src/baa/` is absent.
- Root `action.yml` runs `skills/goat-trail/scripts/baa.py` for `check` and `status` in GitHub Actions with zero PyPI or package installation, and exposes an optional `base` input (auto-detecting `origin/<base>` on `pull_request` and `merge_group` events and failing closed with exit `2` when the base ref cannot be resolved).
- `03_cli_docs_and_hooks.py` confirms docs, core specs, skills, and templates match `build_parser()`.
