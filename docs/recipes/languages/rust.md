# Rust Adapter Recipe

Copy-paste `vibe.toml` configuration for Rust repositories using `cargo fmt --check`, `cargo clippy`, and `cargo test`.

## `vibe.toml`

```toml
version = 1

[gates]
enabled = ["doc-check", "safety-scan", "floor-guard", "config-protection", "custom-checks"]
protected_configs = [
  "vibe.toml",
  ".githooks/*",
  "Cargo.toml",
  "Cargo.lock",
  "rust-toolchain.toml",
  "clippy.toml",
]
floor_patterns = [
  '\bunsafe\s*\{',
  '\.unwrap\s*\(\s*\)',
]

[commands]
fast = [
  { id = "cargo-fmt", cmd = ["cargo", "fmt", "--check"] },
  { id = "cargo-clippy", cmd = ["cargo", "clippy", "--all-targets", "--locked", "--", "-D", "warnings"] },
]
full = [
  { id = "cargo-test", cmd = ["cargo", "test", "--locked"] },
]
```

Remove the `.unwrap()` entry from `floor_patterns` if your test suite uses it freely, or scope Clippy lints (`clippy::unwrap_used`) to library code in `Cargo.toml`.

Built-in `floor-guard` already blocks common Rust suppression attributes and ignored-test markers; `floor_patterns` adds repository-specific bans.

## LSP and MCP Notes

- Configure `rust-analyzer` with `check.command = "clippy"` so editor diagnostics align with `[commands].fast`.
- Keep MCP integrations optional and read-only where possible; enforce correctness through `[commands]` rather than editor plugins.
- Pass `--locked` to `cargo clippy` and `cargo test` so missing or drifted `Cargo.lock` entries fail loudly instead of silently updating dependencies.
- Keep `rust-toolchain.toml` under `protected_configs` so toolchain upgrades go through explicit review.
- For exit-0 JSON scanners such as `semgrep`, use the fail-closed wrapper in [README.md](README.md#fail-closed-json-wrapper-for-exit-0-scanners).
