# Feature Spec: Temp Guard (`camp-guard`)

- **ADR:** [Multi-Member and Multi-Agent Concurrency Hardening](../../../adrs/2026-12-30-multi-member-and-agent-concurrency.md), [v2 Markdown Context OS and Minimal 3-Command CLI](../../../adrs/2026-12-24-v2-markdown-context-os-and-minimal-cli.md)
- **Standards:** [testing.md](../../../../craft/testing.md)

## Contract

`goat/camp/` is strictly CLI-owned and gitignored via `goat/.gitignore`.

- **Whitelist:** Allow only `goat/camp/logs/*.log` and `goat/camp/cache/*.json` as regular single-link files inside those two subdirectories.
- **Foreign entries:** Report any other file, directory, nested subdirectory, wrong extension, or multi-link file under `goat/camp/` with rule `camp-foreign-file` without deleting it.
- **Safe TTL pruning:** During `baa check` (`prune=True`), delete only whitelisted files older than `camp.ttl_days` days (`camp.ttl_days = 0` disables pruning). If another concurrent process removes a file between directory listing and `lstat()`/`unlink()`, ignore `FileNotFoundError` and continue cleanly without flagging it as foreign. During `baa status` (`prune=False`), never delete files.
- **Absent directory:** Pass cleanly when `goat/camp/` does not exist yet.
- **Safety:** Refuse symlinks, reparse points, non-directory `goat/camp/`, permission errors, or non-ENOENT OS inspection/unlink errors with error status (exit `2`).

## Acceptance Criteria

- Absent `goat/camp/` or fresh whitelisted `logs/*.log` and `cache/*.json` entries pass with exit `0`.
- Foreign files, unexpected subdirectories, wrong extensions, or hardlinked files fail with exit `1` and remain untouched on disk.
- Expired whitelisted files are deleted by `baa check` when `ttl_days > 0` and preserved by `baa status`.
- Concurrent deletion (`FileNotFoundError`) during TTL pruning passes cleanly with exit `0`, while `PermissionError` returns error status (exit `2`).
- Non-directory `goat/camp/` or symlink escape returns error status (exit `2`).
