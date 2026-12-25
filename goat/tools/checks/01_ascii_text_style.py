"""Self-hosted custom check enforcing pure ASCII Python source files."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SCAN_DIRS = ("src", "tests")


def main() -> int:
    offenders: list[str] = []
    for dirname in SCAN_DIRS:
        base = ROOT / dirname
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*.py")):
            if "__pycache__" in path.parts:
                continue
            raw = path.read_bytes()
            if any(byte > 127 for byte in raw):
                offenders.append(path.relative_to(ROOT).as_posix())
    if offenders:
        print(f"Non-ASCII bytes found in: {', '.join(offenders)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
