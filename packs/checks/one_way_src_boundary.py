"""Pack check: forbid src/ Python modules from importing sandbox directories."""

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = ROOT / "src"
FORBIDDEN_ROOTS = frozenset({"experiments", "labs", "scripts", "notebooks"})


def main() -> int:
    if not SRC_DIR.is_dir():
        return 0

    offenders: list[str] = []
    for path in sorted(SRC_DIR.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        rel = path.relative_to(ROOT).as_posix()
        try:
            tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=rel)
        except (OSError, UnicodeDecodeError, SyntaxError) as exc:
            print(f"one_way_src_boundary: failed to parse {rel}: {exc}", file=sys.stderr)
            return 2

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root_mod = alias.name.split(".", 1)[0]
                    if root_mod in FORBIDDEN_ROOTS:
                        offenders.append(f"{rel}:{node.lineno}: forbidden import of '{root_mod}'")
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                root_mod = node.module.split(".", 1)[0]
                if root_mod in FORBIDDEN_ROOTS:
                    offenders.append(f"{rel}:{node.lineno}: forbidden import of '{root_mod}'")

    if offenders:
        for line in offenders:
            print(line, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
