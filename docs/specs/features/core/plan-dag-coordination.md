# SPEC: File-Based Multi-Slice DAG Coordination (`Depends-On` / `Owns`)

- **Status:** Accepted
- **Release:** [v0.2](../../releases/v0-2.md)
- **ADR:** [2026-12-23 Multi-Slice DAG, Local Attach, and Map](../../../decisions/2026-12-23-v0-2-dag-local-attach-and-map.md)

## Scope

### In Scope
- Optional static headers `- **Depends-On:**` and `- **Owns:**` in immutable `plan.md` files (under `build/` and legacy tracks).
- `READY` vs `BLOCKED` status derivation for DAG-participating unstarted plans in `vibe doctor --work`.
- Dependency cycle detection, unknown dependency detection, and `Owns` glob validation (`exit 2`).
- Concurrent `Owns` overlap detection across items both in `{READY, IN_PROGRESS}` (`exit 1`).
- Live Mermaid DAG output via `vibe doctor --work --mermaid`.

### Out of Scope
- Automated spawning, messaging, or LLM orchestration of worker agents.
- Mutating `plan.md` files or adding `- **Status:**`.
- Cross-repository or remote dependency graphs.

## Contract

- **Optional headers in `plan.md`** (parsed after stripping fenced code blocks and HTML comments, matching case-insensitively):
  - `- **Depends-On:** <work-id>[, <work-id>...]` -- comma-separated work IDs relative to `.vibe/work/` (normalized POSIX format, no `..`, no backslashes, no leading slash). Value `none` or `-` or empty means no dependencies.
  - `- **Owns:** <posix-glob>[, <posix-glob>...]` -- comma-separated repository-relative POSIX file paths or globs owned by the slice. Value `none` or `-` or empty means no declared ownership globs.
  - `plan.md` remains strictly immutable and MUST still omit `- **Status:**`.
- **Status derivation:**
  - Preserve `PENDING` for standalone non-DAG plans (plans that declare neither `Depends-On` nor `Owns` and are not depended on by any other plan) and for empty `debug/` items.
  - For a DAG-participating plan with no run summaries yet:
    - Emit `BLOCKED` when any referenced dependency's derived status is not `DONE`.
    - Emit `READY` when all referenced dependencies have derived status `DONE` (or `Depends-On` is empty).
  - Existing `IN_PROGRESS`, `STALE`, and `DONE` derivation rules remain unchanged.
- **Fail-closed configuration errors (`exit 2`, `ConfigError`):**
  - `work-dag-cycle`: any dependency cycle (including self-dependency `A -> A`).
  - `work-dag-unknown-dep`: any `Depends-On` target that does not match a discovered work ID.
  - `work-owns-invalid`: any `Owns` glob that is empty, absolute, contains backslashes, contains a drive prefix, contains `.` or `..` segments, ends with `/` (use `dir/**`), or contains control characters (ASCII or C1).
  - CLI usage errors: `--mermaid` without `--work`, or `--mermaid` combined with `--json`.
- **Blocking ownership conflict (`exit 1`):**
  - `work-owns-overlap`: emitted when two distinct concurrent items are BOTH in `{READY, IN_PROGRESS}` and share overlapping `Owns` patterns.
  - Overlap checks MUST detect both:
    - Lexical overlap between literal paths/globs (covering files not yet created on disk).
    - Concrete overlap against existing non-ignored repository files matching both patterns.
  - Items in `{BLOCKED, DONE, PENDING, STALE}` do not conflict with each other as concurrent writers (though `STALE` remains failing under its existing rule).
- **Mermaid output (`vibe doctor --work --mermaid`):**
  - MUST emit a deterministic ASCII `flowchart LR` diagram derived directly from discovered work items and `Depends-On` edges.
  - Node IDs MUST be deterministic sanitized ASCII identifiers (`[A-Za-z0-9_]+`); node labels MUST be quoted and display `work_id` plus derived status (no HTML tags, no raw source lines).
  - When `--mermaid` is passed alongside blocking violations or errors, the command MUST preserve strict exit codes (`1` for blocking findings such as `work-owns-overlap`, `2` for cycles/unknown deps/invalid globs).

## Invariants & Failure Modes

- DAG inspection is purely read-only and deterministic; identical `.vibe/work/` state always yields identical statuses, sorted findings, and Mermaid output.
- All symlink, junction, hardlink, `.git`, and UTF-8 safety rules from `work.py` and `fs.py` continue to apply to `plan.md`.
- `vibe doctor --work` without `--mermaid` preserves existing text and `--json` schemas (`work-ready` / `work-blocked` rules for `skip` status on `READY` / `BLOCKED` items; `fail` on `work-owns-overlap`).

## Verification Matrix

| Case | Input / Scenario | Expected Exit | Expected Behavior |
| :--- | :--- | :---: | :--- |
| Good | `S1` (`DONE`), `S2` and `S3` (`Depends-On: S1`, disjoint `Owns`) | `0` | `S2` and `S3` both report `READY`; `--mermaid` prints valid `flowchart LR` |
| Good | `S4` (`Depends-On: S2, S3`) while `S2` is `IN_PROGRESS` | `0` | `S4` reports `BLOCKED` |
| Good | Legacy standalone `v0-1/*` plan without `Depends-On`/`Owns` | `0` | Continues reporting `PENDING` / `DONE` unchanged |
| Bad | `S2` and `S3` both `READY` (or `IN_PROGRESS`) with overlapping `Owns` | `1` | Emits `work-owns-overlap` on conflicting items |
| Error | Cycle (`A -> B -> A` or `A -> A`), unknown `Depends-On`, or `../escape` in `Owns` | `2` | Fails closed with `work-dag-cycle`, `work-dag-unknown-dep`, or `work-owns-invalid` |
| Error | `vibe doctor --mermaid` (no `--work`) or `vibe doctor --work --mermaid --json` | `2` | Fails closed with CLI usage error |

## Acceptance Criteria

- [x] `Depends-On` and `Owns` parsing ignores fenced code blocks and HTML comments and keeps `plan.md` immutable.
- [x] `vibe doctor --work` accurately derives `PENDING`, `BLOCKED`, `READY`, `IN_PROGRESS`, `STALE`, and `DONE`, fails `exit 2` on cycles/unknown deps/invalid globs, and fails `exit 1` on concurrent `Owns` overlaps.
- [x] `vibe doctor --work --mermaid` emits deterministic ASCII `flowchart LR` output while preserving `0`/`1`/`2` exit codes.
