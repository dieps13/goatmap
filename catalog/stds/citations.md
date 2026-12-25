# Citation & Literature Standard

## When to Use

Read before adding BibTeX entries, writing paper notes or surveys, or citing numbers and prior claims.

## Standard

- Use canonical `author2024keyword` citekeys matching `goat/refs/sources.bib`, `goat/refs/papers/<citekey>.md`, and optional `goat/refs/pdfs/<citekey>.pdf`.
- Never fabricate citekeys, titles, venues, DOIs, quotes, or reported metrics.
- Record `Access` honestly (for example `full-pdf`, `arxiv-html`, `abstract-only`, or `secondary`).
- Quote numbers with exact dataset, split, metric, and unit; mark missing details as unknown.
- Keep `goat/refs/pdfs/` gitignored; commit only text metadata and atomic notes.

## Verification

Confirm every cited citekey exists in `goat/refs/sources.bib` (or enable `bib_citekey_parity.py`).
