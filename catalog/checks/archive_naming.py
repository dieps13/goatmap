"""Catalog check: validate readable archive PDF filenames and finding metadata."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_ARCHIVE_PDF_RE = re.compile(r"^[0-9]{4}_[A-Za-z][A-Za-z0-9-]*_[A-Za-z0-9_]+\.pdf$")
_ARCHIVE_LINE_RE = re.compile(r"^\s*-\s*\*\*Archive:\*\*\s*(.+?)\s*$")


def _resolve_literature_root(root: Path) -> Path:
    root_lit = root / "literature"
    if root_lit.is_dir():
        return root_lit
    return root / "goat" / "literature"


def _check_archive_pdfs(archive_dir: Path, findings: list[str]) -> int | None:
    if not archive_dir.exists():
        return None
    if not archive_dir.is_dir():
        print(
            f"archive_naming: expected directory at {archive_dir.relative_to(ROOT).as_posix()}",
            file=sys.stderr,
        )
        return 2
    rel_dir = archive_dir.relative_to(ROOT).as_posix()
    for path in sorted(archive_dir.iterdir(), key=lambda p: p.name):
        if path.is_file() and path.suffix.lower() == ".pdf":
            if _ARCHIVE_PDF_RE.fullmatch(path.name) is None:
                findings.append(
                    f"{rel_dir}/{path.name}: invalid archive filename "
                    "(expected YYYY_FirstAuthor_ShortTitle.pdf)"
                )
    return None


def _check_finding_notes(findings_dir: Path, findings: list[str]) -> int | None:
    if not findings_dir.is_dir():
        return None
    for path in sorted(findings_dir.iterdir(), key=lambda p: p.name):
        if not path.is_file() or path.suffix.lower() != ".md" or path.name.startswith("_"):
            continue
        rel = path.relative_to(ROOT).as_posix()
        try:
            text = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError) as exc:
            print(f"archive_naming: cannot read {rel}: {exc}", file=sys.stderr)
            return 2

        matched_line: tuple[int, str] | None = None
        for line_no, line in enumerate(text.splitlines(), start=1):
            match = _ARCHIVE_LINE_RE.match(line)
            if match is not None:
                matched_line = (line_no, match.group(1))
                break

        if matched_line is None:
            findings.append(f"{rel}: missing '- **Archive:**' metadata line")
            continue

        line_no, raw_val = matched_line
        if "](" in raw_val:
            findings.append(
                f"{rel}:{line_no}: archive field must use backticks, not a Markdown link"
            )
            continue

        val = raw_val.strip().strip("`").strip()
        if val.lower() == "none":
            continue
        has_sep = "/" in val or "\\" in val or ".." in val
        if has_sep or _ARCHIVE_PDF_RE.fullmatch(val) is None:
            findings.append(
                f"{rel}:{line_no}: invalid archive filename "
                "(expected YYYY_FirstAuthor_ShortTitle.pdf or none)"
            )
    return None


def main() -> int:
    lit_root = _resolve_literature_root(ROOT)
    findings: list[str] = []

    err_code = _check_archive_pdfs(lit_root / "archive", findings)
    if err_code is not None:
        return err_code
    err_code = _check_finding_notes(lit_root / "findings", findings)
    if err_code is not None:
        return err_code

    if findings:
        for item in findings:
            print(item, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
