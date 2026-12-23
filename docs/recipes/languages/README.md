# Language Adapter Recipes

Vibe stays language-agnostic with zero stack plugins. Each repository declares its own fast and full verification commands, protected config paths, and optional `floor_patterns` inside `vibe.toml`, while language intelligence stays with external LSP servers, MCP servers, and standalone skills.

## Recipes

| Language | Guide | Default Fast Commands | Default Full Commands |
| :--- | :--- | :--- | :--- |
| Python | [python.md](python.md) | `ruff`, `tach` (optional) | `pyright`, `pytest` |
| TypeScript | [typescript.md](typescript.md) | `eslint`, `tsc` | `vitest` |
| Go | [go.md](go.md) | `go vet`, `golangci-lint` | `go test` |
| Rust | [rust.md](rust.md) | `cargo fmt --check`, `cargo clippy` | `cargo test` |

All snippets target the `vibe.toml` `version = 1` schema (`[commands].fast`, `[commands].full`, `[gates].protected_configs`, and `[gates].floor_patterns`).

## Fail-Closed JSON Wrapper for Exit-0 Scanners

Some static or accessibility scanners (for example `semgrep` or `axe` CLI wrappers) can exit `0` even when JSON output contains findings. Wrap them with a small pure-stdlib Python script (zero `shell=True`) that converts:

- `0`: valid JSON parsed and zero findings
- `1`: one or more findings reported in JSON output
- `2`: executable missing, non-zero tool error, timeout, or invalid JSON

Save as `scripts/fail_closed_json_scan.py` (or adjust to match your scanner schema):

```python
"""Run a JSON-reporting scanner and fail closed on findings or tool errors."""

import json
import subprocess
import sys


def _no_dup_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    out: dict[str, object] = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f"Duplicate JSON key: {key}")
        out[key] = value
    return out


def count_findings(payload: object, key: str) -> int:
    if not isinstance(payload, dict):
        raise ValueError("Expected top-level JSON object.")
    items = payload.get(key)
    if not isinstance(items, list):
        raise ValueError(f"Expected JSON list for key '{key}'.")
    return len(items)


def main(argv: list[str]) -> int:
    if len(argv) < 3 or argv[1] == "--":
        print("Usage: fail_closed_json_scan.py <findings-key> -- <cmd> [args...]", file=sys.stderr)
        return 2
    findings_key = argv[1]
    if "--" not in argv[2:]:
        print("Missing '--' separator before command.", file=sys.stderr)
        return 2
    sep = argv.index("--", 2)
    cmd = argv[sep + 1 :]
    if not cmd:
        print("Command after '--' must be non-empty.", file=sys.stderr)
        return 2
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            shell=False,
            timeout=300,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        print(f"Scanner invocation failed: {exc}", file=sys.stderr)
        return 2
    if proc.returncode not in (0, 1):
        print(f"Scanner exited with error code {proc.returncode}.", file=sys.stderr)
        return 2
    try:
        payload = json.loads(proc.stdout, object_pairs_hook=_no_dup_keys)
        total = count_findings(payload, findings_key)
    except (json.JSONDecodeError, ValueError) as exc:
        print(f"Invalid scanner JSON output: {exc}", file=sys.stderr)
        return 2
    if total > 0:
        print(f"Blocking findings detected: {total}", file=sys.stderr)
        return 1
    if proc.returncode == 1:
        print("Scanner exited 1 with zero parsed findings; failing closed.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
```

Wire the wrapper into `vibe.toml` under `[commands].full`:

```toml
[commands]
full = [
  { id = "semgrep", cmd = ["python", "scripts/fail_closed_json_scan.py", "results", "--", "semgrep", "--config", "auto", "--json", "."] },
  # For scanners returning a top-level JSON array (such as @axe-core/cli), adapt count_findings.
]
```

Verify the scanner's actual JSON field name (`results`, `violations`, or similar) and confirm both clean pass (`exit 0`) and real finding failure (`exit 1`) plus broken JSON error (`exit 2`). Note that some scanners emit JSON arrays rather than objects; adapt `count_findings` strictly to your tool's schema rather than falling back to `0`.
