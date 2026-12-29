# Literature Survey Standard

## When to Use

Read when searching, screening, selecting, or comparing papers under `goat/tracks/survey/` and comparison tables in `goat/map/briefs/`.

## Standard

- Prioritize sources in order: Q1 journals (SCImago/JCR), then top peer-reviewed conferences (CORE A*/A or field-equivalent venues), then Q2 or preprints.
- Label arXiv and other preprints explicitly as `preprint`, check whether a peer-reviewed version exists, and exclude unverified blogs from main comparison tables.
- Prioritize papers from the last 2-3 years; include older work only when seminal, original benchmarks, or essential to method lineage, and note the reason.
- Record search queries, databases, date range, and inclusion/exclusion criteria in `goat/tracks/survey/<id>/topic.md` and log progress in `steps/*.md`.
- Compare papers inside `goat/map/briefs/` (or optional `literature/surveys/`) using aligned dataset, split, metric, and unit columns; mark missing details as `unknown`.

## Verification

Confirm every surveyed paper has a `literature/sources.bib` entry, explicit venue/year rationale, and aligned comparison metrics.
