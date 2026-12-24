# Feature Spec: Temp Guard (`tmp-guard`)

- **ADR:** [v2 Markdown Context OS and Minimal 3-Command CLI](../../../adrs/2026-12-24-v2-markdown-context-os-and-minimal-cli.md)
- **Standards:** [testing.md](../../../stds/testing.md)

## Contract

`vibe/tmp/` is strictly CLI-owned and gitignored via `vibe/.gitignore`.

- **Whitelist:** Allow only `vibe/tmp/logs/*.log` and `vibe/tmp/cache/*.json` as regular single-link files inside those two subdirectories.
- **Foreign entries:** Report any other file, directory, nested subdirectory, wrong extension, or multi-link file under `vibe/tmp/` with rule `tmp-foreign-file` without deleting it.
- **Safe TTL pruning:** During `vibe check` (`prune=True`), delete only whitelisted files older than `tmp.ttl_days` days (`tmp.ttl_days = 0` disables pruning). During `vibe status` (`prune=False`), never delete files.
- **Absent directory:** Pass cleanly when `vibe/tmp/` does not exist yet.
- **Safety:** Refuse symlinks, reparse points, non-directory `vibe/tmp/`, or OS inspection/unlink errors with error status (exit `2`).

## Acceptance Criteria

- Absent `vibe/tmp/` or fresh whitelisted `logs/*.log` and `cache/*.json` entries pass with exit `0`.
- Foreign files, unexpected subdirectories, wrong extensions, or hardlinked files fail with exit `1` and remain untouched on disk.
- Expired whitelisted files are deleted by `vibe check` when `ttl_days > 0` and preserved by `vibe status`.
- Non-directory `vibe/tmp/` or symlink escape returns error status (exit `2`).
