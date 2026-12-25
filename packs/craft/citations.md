# Citation and Literature Standard

## When to Use

Read before adding BibTeX entries, archiving original PDFs, writing finding notes or surveys, or citing prior numbers.

## Standard

- Store original full-text PDFs as `literature/archive/YYYY_FirstAuthor_ShortTitle.pdf` (pure ASCII, underscores, no spaces, gitignored; for example `2017_Vaswani_Attention_Is_All_You_Need.pdf`).
- Keep canonical `author2024keyword` citekeys (append `a`/`b` for same-year author collisions) identically in `literature/sources.bib` and `literature/findings/<citekey>.md`.
- Link each finding note to its archived PDF using an inline backtick `- **Archive:**` metadata line, never a Markdown link.
- Never fabricate citekeys, titles, venues, DOIs, quotes, or reported metrics; record `Access` honestly (`full-pdf`, `arxiv-html`, `abstract-only`, or `secondary`).
- Quote numbers with exact dataset, split, metric, and unit; mark missing details as `unknown`.

## Verification

Confirm every finding note citekey exists in `literature/sources.bib` (or enable `bib_citekey_parity.py`) and each `- **Archive:**` filename matches `literature/archive/` (or enable `archive_naming.py`).
