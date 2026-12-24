# Feature Spec: CLI Contract

- **ADR:** [v2 Markdown Context OS and Minimal 3-Command CLI](../../../adrs/2026-12-24-v2-markdown-context-os-and-minimal-cli.md)
- **Standards:** [text-style.md](../../../stds/text-style.md), [testing.md](../../../stds/testing.md)

## Commands

Vibe exposes exactly 3 top-level subcommands:

| Command | Flags | Purpose |
| :--- | :--- | :--- |
| `vibe init` | `--local`, `--dry-run`, `--force` | Scaffold Vibe v2 layout, `vibe/config.toml`, and `.githooks/pre-commit`. |
| `vibe status` | `--all`, `--map` | Read-only health report, derived `vibe/works/` states, git summary, and optional symbol map. |
| `vibe check` | `--fast`, `--only <id>`, `--allow-protected` | Run the 5 core checks and configured `[commands]` (`fast` skips `tools-checks` and `[commands].full`). |

## Global Flags

- `-C <dir>`, `--directory <dir>`: run as if started in `<dir>`.
- `--json`: emit a single ASCII JSON object.
- `--debug`: print Python tracebacks on errors.
- `--version`: print CLI name and version (`0.2.0`) and exit `0`.

## Exit Codes and Output

- `0`: pass (or skip with no blocking findings).
- `1`: blocking check or contract violation.
- `2`: tool, config, safety, or invocation error (never masked as `0`).
- Reconfigure `sys.stdout` and `sys.stderr` to UTF-8 (`errors="replace"`) and emit ASCII status tags (`[PASS]`, `[FAIL]`, `[ERR]`, `[SKIP]`).
- Honor `VIBE_ALLOW_PROTECTED=1` identically to `--allow-protected`.

## Acceptance Criteria

- `build_parser()` exposes exactly `init`, `status`, and `check` with only the flags listed above.
- Invalid subcommands, flags, malformed `vibe/config.toml`, and safety errors return exit `2`.
- Passing checks return exit `0`; blocking findings return exit `1`.
- `--json` emits valid ASCII JSON with strict exit code parity.
- `03_cli_docs_and_hooks.py` confirms docs and templates match `build_parser()`.
