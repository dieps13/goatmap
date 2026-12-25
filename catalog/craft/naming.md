# File and Identifier Naming Standard

## When to Use

Read when creating new files, directories, modules, scripts, or dated governance documents.

## Standard

- Treat casing below as starter defaults and customize to match your project stack and team conventions.
- Use pure ASCII filenames with no diacritics or spaces (`kebab-case` for docs, configs, and shell scripts; stack-idiomatic casing such as `snake_case` for Python modules).
- Prefix chronological artifacts (ADRs, RFCs, track folders, dated logs) with `YYYY-MM-DD-<slug>.md` so listings sort naturally.
- Avoid vague or versioned junk names such as `final_v2`, `utils2`, `new_helper`, `temp_fix`, or `test_new`.
- Name modules, classes, and functions after one concrete responsibility rather than broad buckets like `misc` or `common`.

## Verification

Review newly added paths and public names during code review before merging or committing.
