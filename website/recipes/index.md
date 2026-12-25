# Languages & Custom Checks

Copy-paste `goat/config.toml` (`version = 2`, GoatMap `0.3.1`) configurations for shipping languages and `lab` research repos, plus how to add repository-specific checks under `goat/tools/checks/*.py`. GoatMap ships zero language plugins and runs every tool directly with `shell=False`.

For opt-in `goat/docs/stds/` playbooks and ready-to-copy Python checks, browse the [Standards & Checks Catalog](./catalog.md).

## Python

```toml
version = 2
profile = "prod"
mode = "guided"
reviewer = "both"

[protected]
files = ["goat/config.toml", "goat/RULES.md", ".githooks/*", "pyproject.toml"]

[commands]
fast = [
  { id = "ruff", cmd = ["ruff", "check", "."], timeout = 60 },
]
full = [
  { id = "pyright", cmd = ["pyright"], timeout = 120 },
  { id = "pytest", cmd = ["pytest", "-q"], timeout = 600 },
]
```

## Research / Lab (`profile = "lab"`)

```toml
version = 2
profile = "lab"
mode = "guided"
reviewer = "both"

[protected]
files = ["goat/config.toml", "goat/RULES.md", ".githooks/*"]

[works]
plan_tracks = ["lab", "deliver"]
log_tracks = ["survey"]
lab_tracks = ["lab"]

[commands]
fast = [
  { id = "ruff", cmd = ["ruff", "check", "src", "scripts", "tests"], timeout = 60 },
]
full = [
  { id = "smoke", cmd = ["pytest", "-q", "tests"], timeout = 300 },
]
```

Keep full-text whitepapers in `goat/refs/pdfs/<citekey>.pdf` (gitignored), register metadata once in `goat/refs/sources.bib`, and write distilled atomic notes under `goat/refs/papers/<citekey>.md`.

## TypeScript

```toml
version = 2
profile = "prod"
mode = "guided"
reviewer = "both"

[protected]
files = ["goat/config.toml", "goat/RULES.md", ".githooks/*", "package.json", "tsconfig.json"]

[commands]
fast = [
  { id = "tsc", cmd = ["npx", "--no-install", "tsc", "--noEmit"], timeout = 120 },
  { id = "eslint", cmd = ["npx", "--no-install", "eslint", "."], timeout = 120 },
]
full = [
  { id = "vitest", cmd = ["npx", "--no-install", "vitest", "run"], timeout = 300 },
]
```

In CI, install dependencies with lifecycle scripts disabled: `npm ci --ignore-scripts`.

## Go

```toml
version = 2
profile = "prod"
mode = "guided"
reviewer = "both"

[protected]
files = ["goat/config.toml", "goat/RULES.md", ".githooks/*", "go.mod", "go.sum"]

[commands]
fast = [
  { id = "go-vet", cmd = ["go", "vet", "./..."], timeout = 120 },
  { id = "golangci-lint", cmd = ["golangci-lint", "run"], timeout = 180 },
]
full = [
  { id = "go-test", cmd = ["go", "test", "-race", "./..."], timeout = 600 },
]
```

## Rust

```toml
version = 2
profile = "prod"
mode = "guided"
reviewer = "both"

[protected]
files = ["goat/config.toml", "goat/RULES.md", ".githooks/*", "Cargo.toml", "Cargo.lock"]

[commands]
fast = [
  { id = "cargo-fmt", cmd = ["cargo", "fmt", "--check"], timeout = 60 },
  { id = "cargo-clippy", cmd = ["cargo", "clippy", "--all-targets", "--locked", "--", "-D", "warnings"], timeout = 300 },
]
full = [
  { id = "cargo-test", cmd = ["cargo", "test", "--locked"], timeout = 600 },
]
```

## Custom Repo Checks (`goat/tools/checks/*.py`)

Convert recurring code-review mistakes into permanent checks instead of adding more prose to `goat/RULES.md`. Drop standalone Python scripts into `goat/tools/checks/*.py`; the `tools-checks` core check discovers and runs them in sorted filename order during full `gmap check` (or individually via `gmap check --only tools-checks`).

Contract for every script:

- Exit `0`: pass
- Exit `1`: blocking violation (first non-empty line on stderr or stdout becomes the finding message)
- Exit `2` or any other code / timeout (`30s` default): tool error
- Avoid `shell=True`, use explicit UTF-8 encoding, and stay strictly within the repository root

Example `goat/tools/checks/01_no_todo_without_issue.py`:

```python
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
TARGET_DIR = ROOT / "src"


def main() -> int:
    for path in sorted(TARGET_DIR.rglob("*.py")):
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if "TODO" in line and "#" not in line:
                rel = path.relative_to(ROOT).as_posix()
                print(f"{rel}:{lineno}: TODO must reference an issue ID (#123)")
                return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

Run it immediately with:

```powershell
gmap check --only tools-checks
```

## Running a Single Command

Test any configured `[commands]` entry directly without running the full suite:

```powershell
gmap check --only lint
gmap check --only tests --json
```
