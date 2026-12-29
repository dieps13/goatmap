# Experiment & Reproducibility Standard

## When to Use

Read before designing experiments, modifying data pipelines, running evaluations, or reporting metrics.

## Standard

- Keep `data/raw/` immutable; write derived datasets to `data/processed/` with a tracked `manifest.json` containing checksums.
- Enforce one-way `experiments/`, `labs/`, `scripts/`, `notebooks/ -> src/`; keep reusable logic in `src/<pkg>/` with tiny-fixture smoke tests before expensive runs.
- Record commit SHA, random seed, config snapshot, command, and dataset version per run; keep `data/`, `artifacts/`, checkpoints, and `literature/archive/` out of git.
- Vet every benchmark before reporting: confirm work actually ran inside timed or evaluated paths, count errors, compare equally tuned sides on identical data, and sanity-check physical limits.
- Run at least 5 alternating trials or multiple seeds; report median, range, limiter, and end-to-end impact, and mark `inconclusive` whenever evidence is missing or gap falls within noise.
- Log outcomes honestly in `goat/tracks/lab/` using `confirmed`, `disproved`, or `inconclusive`.

## Verification

Re-run the smoke test on tiny fixtures and confirm `git status` excludes heavy outputs and PDFs.
