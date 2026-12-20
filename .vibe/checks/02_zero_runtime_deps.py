"""Self-hosted custom check enforcing zero runtime dependencies in pyproject.toml."""

import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    pyproject = ROOT / "pyproject.toml"
    try:
        data = tomllib.loads(pyproject.read_text(encoding="utf-8-sig"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        print(f"Cannot read pyproject.toml: {exc}", file=sys.stderr)
        return 2
    project = data.get("project", {})
    deps = project.get("dependencies", []) if isinstance(project, dict) else []
    if deps != []:
        print("project.dependencies must remain empty for v0.1", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
