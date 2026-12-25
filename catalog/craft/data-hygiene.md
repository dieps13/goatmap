# Data Hygiene Standard

## When to Use

Read when ingesting, cleaning, splitting, transforming, or versioning datasets in `lab` projects.

## Standard

- Lock train, validation, and test splits with fixed seeds and group, entity, or time separation before scaling, tokenization, imputation, or feature selection to prevent leakage.
- Keep `data/raw/` immutable and read-only; write every cleaned or derived output to `data/processed/`.
- Verify row counts, schemas, duplicate keys, label balance, and `NaN`/`Inf` counts after each transformation step.
- Record source, command, script version, and checksums for derived datasets in `data/processed/manifest.json`.
- Keep heavy raw and processed data files out of git; commit only small fixtures, scripts, and manifests.

## Verification

Run the data pipeline smoke test on a tiny fixture and confirm `git status` excludes heavy data files.
