# Feature Spec: CLI Contract

- **ADR:** [v0.3 Profiles and Control Modes](../../../adrs/2026-12-24-v0-3-profiles-and-control-modes.md), [Composable Capabilities and `rnd` Preset](../../../adrs/2026-12-29-composable-capabilities-and-rnd-preset.md), [Plugin-First Distribution and Opt-In Hooks](../../../adrs/2026-12-29-plugin-first-distribution-and-opt-in-hooks.md), [Leave a Trail and Recorded Checks](../../../adrs/2026-12-29-leave-a-trail-and-recorded-checks.md)
- **Standards:** [text-style.md](../../../../craft/text-style.md), [testing.md](../../../../craft/testing.md)

## Commands

Goatmap exposes exactly 3 top-level subcommands:

| Command | Flags | Purpose |
| :--- | :--- | :--- |
| `baa init` | `--profile {prod,lab,rnd}`, `--with <caps>`, `--mode {cruise,guided,strict}`, `--reviewer {human,agent,both}`, `--hooks`, `--protect-main`, `--protect-after-tag <glob>`, `--local`, `--dry-run`, `--force` | Scaffold preset or custom capabilities (`specs,briefs,literature`), composed `LAWS.md`/`TRAIL.md`, `goat/config.toml`, and optional `.githooks/pre-commit` (`--hooks`). |
| `baa status` | `--all`, `--map` | Read-only health report showing active `profile`/`mode`/`reviewer`/`capabilities`, derived `goat/tracks/` states, git summary, and optional symbol map. |
| `baa check` | `--fast`, `--only <id>`, `--allow-protected`, `--allow-main`, `--record <track>`, `--actor <name>` | Run the 7 core checks and configured `[commands]` (`fast` skips `gear-checks` and `[commands].full`; `--record` writes a verified receipt under `runs/` for full checks only). |

## Global Flags

- `-C <dir>`, `--directory <dir>`: run as if started in `<dir>`.
- `--json`: emit a single ASCII JSON object.
- `--debug`: print Python tracebacks on errors.
- `--version`: print CLI name and version (`0.6.0`) and exit `0`.

## Exit Codes and Output

- `0`: pass (or skip with no blocking findings).
- `1`: blocking check or contract violation.
- `2`: tool, config, safety, or invocation error (never masked as `0`).
- Reconfigure `sys.stdout` and `sys.stderr` to UTF-8 (`errors="replace"`) and emit ASCII status tags (`[PASS]`, `[FAIL]`, `[ERR]`, `[SKIP]`).
- Honor `GOAT_ALLOW_PROTECTED=1` identically to `--allow-protected`.
- Honor `GOAT_ALLOW_MAIN=1` identically to `--allow-main`.

## Acceptance Criteria

- `build_parser()` exposes exactly `init`, `status`, and `check` with only the flags listed above.
- Invalid subcommands, flags, enum values for `--profile`/`--mode`/`--reviewer`, malformed `goat/config.toml`, and safety errors return exit `2`.
- Passing checks return exit `0`; blocking findings return exit `1`.
- `--json` emits valid ASCII JSON with strict exit code parity.
- `skills/goat-trail/scripts/baa.py` provides a zero-dependency plugin launcher invoking `goatmap.cli:main` using bundled `../../../src/` (or an installed `goatmap` package), exiting `2` with `[ERR]` and `fix:` when neither is found.
- Root `action.yml` runs `skills/goat-trail/scripts/baa.py` for `check` and `status` in GitHub Actions without PyPI or `pip install`.
- `03_cli_docs_and_hooks.py` confirms docs and templates match `build_parser()`.
