# Feature Spec: CLI Contract

- **ADR:** [v0.3 Profiles and Control Modes](../../../adrs/2026-12-24-v0-3-profiles-and-control-modes.md)
- **Standards:** [text-style.md](../../../../craft/text-style.md), [testing.md](../../../../craft/testing.md)

## Commands

GoatMap exposes exactly 3 top-level subcommands:

| Command | Flags | Purpose |
| :--- | :--- | :--- |
| `gmap init` | `--profile {prod,lab}`, `--mode {cruise,guided,strict}`, `--reviewer {human,agent,both}`, `--local`, `--dry-run`, `--force` | Scaffold profile layout (`prod` or `lab`), composed `LAWS.md`/`TRAIL.md`, `goat/config.toml`, and `.githooks/pre-commit`. |
| `gmap status` | `--all`, `--map` | Read-only health report showing active `profile`/`mode`/`reviewer`, derived `goat/tracks/` states, git summary, and optional symbol map. |
| `gmap check` | `--fast`, `--only <id>`, `--allow-protected` | Run the 5 core checks and configured `[commands]` (`fast` skips `gear-checks` and `[commands].full`). |

## Global Flags

- `-C <dir>`, `--directory <dir>`: run as if started in `<dir>`.
- `--json`: emit a single ASCII JSON object.
- `--debug`: print Python tracebacks on errors.
- `--version`: print CLI name and version (`0.4.0`) and exit `0`.

## Exit Codes and Output

- `0`: pass (or skip with no blocking findings).
- `1`: blocking check or contract violation.
- `2`: tool, config, safety, or invocation error (never masked as `0`).
- Reconfigure `sys.stdout` and `sys.stderr` to UTF-8 (`errors="replace"`) and emit ASCII status tags (`[PASS]`, `[FAIL]`, `[ERR]`, `[SKIP]`).
- Honor `GOAT_ALLOW_PROTECTED=1` identically to `--allow-protected`.

## Acceptance Criteria

- `build_parser()` exposes exactly `init`, `status`, and `check` with only the flags listed above.
- Invalid subcommands, flags, enum values for `--profile`/`--mode`/`--reviewer`, malformed `goat/config.toml`, and safety errors return exit `2`.
- Passing checks return exit `0`; blocking findings return exit `1`.
- `--json` emits valid ASCII JSON with strict exit code parity.
- `03_cli_docs_and_hooks.py` confirms docs and templates match `build_parser()`.
