# Python Adapter Recipe

Copy-paste `vibe.toml` configuration for Python `>= 3.11` repositories using `ruff`, `pyright`, `pytest`, and optional `tach` module boundary enforcement.

## `vibe.toml`

```toml
version = 1

[gates]
enabled = ["doc-check", "safety-scan", "floor-guard", "config-protection", "custom-checks"]
protected_configs = ["vibe.toml", ".githooks/*", "pyproject.toml", "tach.toml"]
floor_patterns = [
  '\beval\s*\(',
  '\bexec\s*\(',
  'subprocess\..*shell\s*=\s*True',
]

[commands]
fast = [
  { id = "ruff", cmd = ["ruff", "check", "."] },
  { id = "tach", cmd = ["tach", "check"] },
]
full = [
  { id = "pyright", cmd = ["pyright"] },
  { id = "pytest", cmd = ["pytest", "-q"] },
]
```

If your repository does not use `tach`, remove the `tach` entry from `[commands].fast` and `tach.toml` from `protected_configs`.

Built-in `floor-guard` already blocks common Python suppression comments and skipped-test markers; `floor_patterns` adds repository-specific bans.

## LSP and MCP Notes

- Configure `pyright` (strict mode in `pyproject.toml`) or `basedpyright` as the Python LSP server for type diagnostics and symbol navigation.
- Run `ruff` in check mode (and `S602`/`S604`/`S605` rules) rather than relying on editor formatting alone.
- Keep MCP servers scoped read-only where possible, and never auto-install servers from repository scripts.
- For exit-0 JSON scanners such as `semgrep`, use the fail-closed wrapper in [README.md](README.md#fail-closed-json-wrapper-for-exit-0-scanners).

## Install Hygiene

Pin tool versions inside your virtual environment (`python -m pip install -e ".[dev]"`) and keep runtime `dependencies = []` for library cores that do not need third-party packages.
