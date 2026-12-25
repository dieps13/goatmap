"""Catalog check: ensure every goat/refs/papers/<citekey>.md exists in sources.bib."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PAPERS_DIR = ROOT / "goat" / "refs" / "papers"
BIB_PATH = ROOT / "goat" / "refs" / "sources.bib"
_ENTRY_RE = re.compile(r"@[A-Za-z]+\s*\{\s*([^,\s]+)\s*,")


def main() -> int:
    if not PAPERS_DIR.is_dir():
        return 0
    notes = sorted(
        path
        for path in PAPERS_DIR.iterdir()
        if path.is_file() and path.suffix.lower() == ".md" and not path.name.startswith("_")
    )
    if not notes:
        return 0
    if not BIB_PATH.is_file():
        print("goat/refs/sources.bib missing while paper notes exist", file=sys.stderr)
        return 1
    try:
        bib_text = BIB_PATH.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        print(f"bib_citekey_parity: cannot read sources.bib: {exc}", file=sys.stderr)
        return 2

    citekeys = {match.group(1) for match in _ENTRY_RE.finditer(bib_text)}
    missing = [path.stem for path in notes if path.stem not in citekeys]
    if missing:
        for key in missing:
            print(f"goat/refs/papers/{key}.md: citekey '{key}' missing from sources.bib")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
