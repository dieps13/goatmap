# Notebook Standard

## When to Use

Read when creating, editing, reviewing, or committing Jupyter notebooks (`.ipynb`).

## Standard

- Store interactive notebooks under `notebooks/` with sortable numeric prefixes (`01_eda.ipynb`, `02_eval.ipynb`).
- Strip all cell outputs and execution counts before committing (Clear All Outputs or `nbstripout`).
- Import reusable code one-way from `src/<pkg>/`; promote logic copied twice into `src/` with tests.
- Keep long training jobs, sweeps, and repeatable pipelines in `scripts/`, not notebooks.
- Export generated plots and tables to `artifacts/` (gitignored) rather than embedding base64 outputs.

## Verification

Run `ipynb_clean.py` (under `vibe/tools/checks/`) and `vibe check --only safety` before committing.
