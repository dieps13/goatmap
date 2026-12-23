# Go Adapter Recipe

Copy-paste `vibe.toml` configuration for Go repositories using `go vet`, `golangci-lint`, and `go test`.

## `vibe.toml`

```toml
version = 1

[gates]
enabled = ["doc-check", "safety-scan", "floor-guard", "config-protection", "custom-checks"]
protected_configs = [
  "vibe.toml",
  ".githooks/*",
  "go.mod",
  "go.sum",
  ".golangci.yml",
]
floor_patterns = [
  '\bunsafe\.Pointer\b',
  '\bexec\.Command\s*\(\s*"sh"',
]

[commands]
fast = [
  { id = "go-vet", cmd = ["go", "vet", "./..."] },
  { id = "golangci-lint", cmd = ["golangci-lint", "run"] },
]
full = [
  { id = "go-test", cmd = ["go", "test", "-race", "./..."] },
]
```

If CGO is disabled in your environment, drop `-race` from `go-test` (or enable CGO in CI so race detection still runs).

Built-in `floor-guard` already blocks common Go suppression directives and skipped-test calls; `floor_patterns` adds repository-specific bans.

## LSP and MCP Notes

- Configure `gopls` as the Go LSP server with workspace staticcheck enabled to match CI lint rules.
- Keep MCP integrations optional and read-only where possible; enforce correctness through `[commands]` rather than editor plugins.
- Keep `golangci-lint` pinned to a specific version in CI and local developer setups to avoid lint drift across releases.
- Use `go test -count=1 ./...` when you need to bypass Go's test cache during flake investigation.
- For exit-0 JSON scanners such as `semgrep`, use the fail-closed wrapper in [README.md](README.md#fail-closed-json-wrapper-for-exit-0-scanners).
