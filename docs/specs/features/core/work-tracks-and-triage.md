# SPEC: Two-Track Work Ledger (`build/` and `debug/`) and Triage

- **Status:** Accepted
- **Release:** [v0.1.1](../../releases/v0-1-1.md)
- **ADR:** [2026-12-22 Verified Evidence & Work Tracks](../../../decisions/2026-12-22-verified-evidence-and-work-tracks.md)

## Scope

### In Scope
- Two-track discovery in `vibe doctor --work`:
  - `.vibe/work/build/<release>/<work-id>/` for planned feature slices.
  - `.vibe/work/debug/<YYYY-MM-DD-slug>/` for standalone bugs and whole-repo audits.
- Backwards-compatible discovery for legacy `.vibe/work/<release>/<work-id>/` items (such as `v0-1/*`).
- Append-only `findings.tsv` parser and triage validator enforced by `vibe doctor --work`.

### Out of Scope
- Tracked issue-tracker synchronization or remote PR comment posting.
- `Depends-On` / `Owns` DAG inspection across concurrent slices.
- Phase 2 `--local` brownfield attachment mode.

## Contract

- **Directory tracks:**
  - `build`: `.vibe/work/build/<release>/<work-id>/` containing immutable `plan.md` (no `- **Status:**`), `runs/*.md`, and optional `evidence/`.
  - `debug`: `.vibe/work/debug/<YYYY-MM-DD-slug>/` containing `findings.tsv`, optional `runs/*.md` (not inspected by `vibe doctor --work`), and optional `evidence/` (no `plan.md` required).
  - `legacy`: `.vibe/work/<release>/<work-id>/` (any non-`build`, non-`debug` top-level directory under `.vibe/work/` containing `plan.md`) continues to validate with existing rules.
- **`findings.tsv` schema:**
  - UTF-8 LF tab-separated file with exact header row:
    `id\tseverity\tsource\tlocation\tsummary\tdecision\treason\tevidence\tcommit`
  - Allowed `severity`: `HIGH`, `MEDIUM`, `LOW`.
  - Allowed `decision`: `open`, `fixed`, `deferred`, `rejected`.
  - `id` values MUST be non-empty and unique within the file.
  - `id`, free-text columns (`source`, `location`, `summary`, `reason`), and non-marker `commit` values starting with `=`, `+`, `-`, or `@` (after leading whitespace/control chars) MUST be escaped with a leading `'` to prevent spreadsheet formula injection.
- **Triage enforcement in `vibe doctor --work`:**
  - Any `HIGH` or `MEDIUM` row with `decision == open` blocks completion and emits `triage-open` (exit `1`).
  - `LOW` rows with `decision == open` remain visible as non-blocking skip/note unless policy tightens later.
  - Every `fixed` row MUST reference at least one valid passing (`green`) evidence ID present in `<debug-dir>/evidence/` (`triage-missing-evidence`); an optional `red` reproduction evidence ID may also be listed (comma-separated).
  - Every `deferred` or `rejected` row MUST provide a non-empty `reason` (`triage-missing-reason`).
  - Malformed TSV rows (wrong column count, invalid enum, duplicate ID, unescaped formula prefix) fail closed with `triage-invalid`.
  - A `debug/` item reaches `DONE` only when `findings.tsv` has zero validation/triage issues, all `fixed` rows point to valid `green` evidence (and existing git commit when specified), and all `HIGH`/`MEDIUM` rows are resolved.

## Invariants & Failure Modes

- `.vibe/work/` remains gitignored so parallel agents never create git merge conflicts.
- Symlink/junction/hardlink refusal and UTF-8 decoding rules apply to all `findings.tsv`, `plan.md`, `runs/*.md`, and `evidence/` reads.
- Unparseable or missing-header `findings.tsv` fails closed (never silently treated as empty).

## Verification Matrix

| Case | Input / Scenario | Expected Exit | Expected Behavior |
| :--- | :--- | :---: | :--- |
| Good | `debug/` item with `HIGH` row `fixed` + valid `green` evidence + `LOW` row `deferred` with reason | `0` | Reports `DONE` for the debug item |
| Good | Legacy `v0-1/*` dirs alongside new `build/` and `debug/` dirs | `0` | All tracks discovered and reported accurately |
| Bad | `HIGH` or `MEDIUM` row left `open` | `1` | Emits `triage-open` |
| Bad | `fixed` row missing evidence or pointing to `red`/`fail`/tampered evidence | `1` | Emits `triage-missing-evidence` or evidence rule |
| Bad | `deferred` or `rejected` row with empty `reason` | `1` | Emits `triage-missing-reason` |
| Bad | Unescaped `=SUM(A1)` in `summary`, duplicate ID, or bad header | `1` | Emits `triage-invalid` |

## Acceptance Criteria

- [x] `vibe doctor --work` discovers and validates `build/`, `debug/`, and legacy `v0-1/*` tracks cleanly in both text and `--json` modes.
- [x] All `findings.tsv` validation, formula-escape, and evidence-linking rules have `good` + `bad` tests.
- [x] An E2E test exercises the full audit-and-fix flow: capture `red` proof -> record `HIGH` finding -> fix -> capture `green` proof -> update `findings.tsv` -> `vibe doctor --work` exits `0`.
