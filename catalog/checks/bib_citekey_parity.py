"""Catalog check: ensure every literature/findings/<citekey>.md exists in sources.bib."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_ENTRY_RE = re.compile(r"@[A-Za-z]+\s*\{\s*([^,\s]+)\s*,")


def _resolve_literature_root(root: Path) -> Path:
    root_lit = root / "literature"
    if root_lit.is_dir():
        return root_lit
    return root / "goat" / "literature"


def main() -> int:
    lit_root = _resolve_literature_root(ROOT)
    findings_dir = lit_root / "findings"
    bib_path = lit_root / "sources.bib"
    if not findings_dir.is_dir():
        return 0
    notes = sorted(
        path
        for path in findings_dir.iterdir()
        if path.is_file() and path.suffix.lower() == ".md" and not path.name.startswith("_")
    )
    if not notes:
        return 0
    if not bib_path.is_file():
        print(
            f"{bib_path.relative_to(ROOT).as_posix()} missing while finding notes exist",
            file=sys.stderr,
        )
        return 1
    try:
        bib_text = bib_path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        print(f"bib_citekey_parity: cannot read sources.bib: {exc}", file=sys.stderr)
        return 2

    citekeys = {match.group(1) for match in _ENTRY_RE.finditer(bib_text)}
    missing = [path.stem for path in notes if path.stem not in citekeys]
    if missing:
        rel_findings = findings_dir.relative_to(ROOT).as_posix()
        for key in missing:
            print(f"{rel_findings}/{key}.md: citekey '{key}' missing from sources.bib")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
