# SPEC: Verified Evidence Recording (`vibe check --record`)

- **Status:** Accepted
- **Release:** [v0.1.1](../../releases/v0-1-1.md)
- **ADR:** [2026-12-22 Verified Evidence & Work Tracks](../../../decisions/2026-12-22-verified-evidence-and-work-tracks.md)

## Scope

### In Scope
- CLI flags `--record <work-dir>` and `--expect-fail` on `vibe check`.
- Deterministic sanitized evidence log and JSON metadata generation under `<work-dir>/evidence/`.
- Deterministic `content_sha256` computation covering non-ignored repository files (excluding `.vibe/work/`) against live disk and committed git trees.
- Evidence verification in `vibe doctor --work` when `runs/*.md` references `- **Evidence:** <id>[, <id>...]`.

### Out of Scope
- Automated background daemon logging or external CI artifact uploads.
- `findings.tsv` triage rules (covered by [Work Tracks & Triage](work-tracks-and-triage.md)).

## Contract

- **CLI flags on `vibe check`:**
  - `--record <work-dir>`: write verification evidence under `<work-dir>/evidence/`.
  - `--expect-fail`: capture a red reproduction run; MUST exit `2` when passed without `--record`.
- **Containment:** `<work-dir>` MUST resolve inside `<repo>/.vibe/work/`, MUST NOT escape via `..`, drive-relative paths, symlinks, junctions, or hardlinks, and MUST NOT reside inside `.git/`.
- **Exit-code semantics:**
  - Normal `--record`:
    - Check pass (`0`) -> write `kind="green"` evidence (`recorded_exit_code=0`), exit `0`.
    - Check fail (`1`) -> write `kind="fail"` diagnostic evidence (`recorded_exit_code=1`), exit `1`.
    - Check error (`2`) -> exit `2` without masking.
  - `--record --expect-fail`:
    - Check fail (`1`) -> write `kind="red"` evidence (`recorded_exit_code=1`), exit `0` (reproduction captured).
    - Check pass (`0`) -> MUST NOT write valid red proof; exit `1` (expected failure did not occur).
    - Check error (`2`) -> exit `2` without masking.
- **Evidence files under `<work-dir>/evidence/`:**
  - `<evidence-id>.log`: UTF-8 LF sanitized check output capped to the last 200 lines / 20 KB (with `[truncated]` prefix when truncated, replacing local `<REPO>`, `<HOME>`, and `<TMP>` paths at path-name boundaries before hashing; no raw secrets or leaked source lines; preserves gate summary lines).
  - `<evidence-id>.json`: single ASCII JSON object (`ensure_ascii=True`) with keys:
    `schema_version` (`1`), `id`, `kind` (`"green"` | `"red"` | `"fail"`), `timestamp_utc`, `stage`, `gate`, `recorded_exit_code`, `git_head`, `content_sha256`, `log_file`, `output_sha256`.
- **`content_sha256`:** Deterministic SHA-256 over sorted `(rel_path, git blob OID)` entries across tracked and non-ignored untracked repository files (excluding `.vibe/work/`), hashed via read-only `git hash-object --stdin-paths` for live workspaces and `git ls-tree -r -z` for commits so Windows `core.autocrlf` normalization matches committed git trees identically and subsequent unrelated commits do not invalidate historical `DONE` records.
- **`vibe doctor --work` verification:**
  - Reads `- **Evidence:** <id>[, <id>...]` header from `runs/*.md`. Runs under `.vibe/work/build/` with coordinator/solo `Result: pass` MUST include `- **Evidence:**` (missing emits `evidence-missing` and blocks `DONE`); legacy runs outside `build/` (such as `v0-1/*`) without `Evidence:` remain valid.
  - Validates `<evidence-id>.json` schema (including `log_file == "<evidence-id>.log"`), confirms `<log_file>` exists inside `<work-dir>/evidence/`, checks `sha256(<log_file>) == output_sha256`, checks `kind` and `recorded_exit_code` match expectations (`green` + `0` required for at least one passing proof; `red` proofs validate exit `1` and log integrity without requiring post-fix `content_sha256`; diagnostic `fail` records emit `evidence-failed`), and verifies `content_sha256` freshness on `green` proofs.
  - Emits exact finding rules: `evidence-missing`, `evidence-tampered`, `evidence-failed`, `evidence-stale`.

## Invariants & Failure Modes

- All evidence writes MUST use `atomic_write_text` (refusing symlinks, junctions, and hardlinks) with UTF-8 LF encoding.
- Evidence IDs MUST be safe bare filenames (`[A-Za-z0-9._-]+`) with no path separators or `..`.
- Error conditions (`--expect-fail` without `--record`, invalid `<work-dir>`, malformed evidence JSON, unreadable git tree) MUST fail closed with exit `2`.

## Verification Matrix

| Case | Input / Scenario | Expected Exit | Expected Behavior |
| :--- | :--- | :---: | :--- |
| Good | `vibe check --record .vibe/work/build/v0-1-1/s1` on clean repo | `0` | Writes `green` `.log` + `.json` matching `output_sha256` and `content_sha256` |
| Good | `vibe check --record .vibe/work/debug/d1 --expect-fail` on failing check | `0` | Writes `red` proof (`recorded_exit_code=1`) |
| Bad | `vibe check --record ... --expect-fail` on passing check | `1` | Refuses to record red proof and exits `1` |
| Bad | Tampered `.log` or edited repo file after green evidence | `1` | `vibe doctor --work` flags `evidence-tampered` or `evidence-stale` |
| Error | `--expect-fail` without `--record`, or `--record ../outside` | `2` | Fails closed without creating files |

## Acceptance Criteria

- [x] `vibe check --record` and `--expect-fail` match all exit-code and schema rules above.
- [x] `vibe doctor --work` catches missing, tampered, failed, and stale evidence while keeping legacy `v0-1/*` runs valid.
- [x] Unit tests verify containment refusal, symlink/hardlink refusal, path sanitization, `output_sha256`, and `content_sha256` against both live disk and committed git trees.
