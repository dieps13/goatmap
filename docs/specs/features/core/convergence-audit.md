# SPEC: Append-Only Post-Implementation Convergence Audit

- **Status:** Accepted
- **Release:** [v0.4](../../releases/v0-4.md)

## Scope

### In Scope
- Deterministic read-only convergence auditor `vibe.core.converge` comparing real repository files and symbols against normative spec markers, optional plan `Owns` files, and optional diff vs `--base`.
- Exact 4-category gap classification: `missing`, `partial`, `contradicts`, `unrequested`.
- Zero file mutation when converged; opt-in append-only remediation output restricted inside `.vibe/work/` when gaps remain.
- CLI wiring via `vibe doctor --converge <spec> [--plan <plan.md>] [--base <ref>] [--append-to <path>]` (Slice 5).

### Out of Scope
- Trusting `- [x]` checkboxes or run summary prose as proof of implementation.
- Rewriting prior specs, plans, or ADRs, or running external LLMs.

## Contract

Follows shared exit codes in [CLI Contract](cli-contract.md) and safety invariants in [Runtime Safety](runtime-safety.md):
- **Non-evidence rule:** Checked `- [x]` boxes and run summary claims are ignored as implementation proof.
- **Inputs:**
  - `spec_path`: safe relative/repo-contained Markdown spec file (refuse symlinks/hardlinks/traversal/invalid UTF-8 -> `exit 2`).
  - Optional `plan_path`: immutable `plan.md` inside `.vibe/work/` contributing declared `Owns` paths (ignore comments/fences).
  - Optional `base_ref`: valid git commit ref contributing changed files from `git diff --name-only <base_ref>..HEAD` (plus working tree changes).
  - Optional `append_to`: target Markdown file strictly inside `.vibe/work/` for append-only remediation items when gaps exist.
- **4 Gap Categories:**
  - `missing`: spec `<!-- enforced: path::symbol -->` target file does not exist, or declared plan `Owns` file is missing on disk.
  - `partial`: enforced target file exists on disk, but the declared `<symbol>` definition is missing, or a declared code file under `src/` lacks any matching test file reference when plan declares test `Owns` missing.
  - `contradicts`: malformed/unsafe `<!-- enforced: ... -->` marker, or spec declares a forbidden/stale marker (e.g., `<!-- forbidden: path::regex -->` matched on disk).
  - `unrequested`: when `base_ref` and `plan_path` are both supplied, changed files in the diff that fall outside the plan's declared `Owns` globs (excluding `.vibe/`).
- **Non-mutation & append-only output:**
  - When zero gaps are found: return `converged=True` (`exit 0`) and NEVER touch `--append-to` or any file (byte-for-byte unchanged).
  - When gaps are found: return `converged=False` (`exit 1`). If `--append-to` is provided, validate it sits strictly under `.vibe/work/` (refuse symlinks/hardlinks/outside paths -> `exit 2`), read existing bytes, and append a dated `## Convergence Audit Findings (<UTC date>)` section preserving all prior bytes verbatim.

## Invariants & Failure Modes

- Symlinks, hardlinks, junctions, path traversal outside repo root, `--append-to` outside `.vibe/work/`, invalid UTF-8, or invalid `--base` refs MUST fail closed with `exit 2`.
- Output is deterministic (sorted by category, path, marker) and strictly ASCII; raw source lines are never echoed.
- ReDoS-safe marker regex (`<!--\s*enforced:(.*?)-->`).

## Verification Matrix

| Case | Input / Scenario | Expected Exit | Expected Behavior |
| :--- | :--- | :---: | :--- |
| Good | All spec markers exist with matching symbols, all `Owns` exist, no unrequested diff files | `0` | Converged; `--append-to` file remains untouched byte-for-byte |
| Bad | Spec has checked `- [x]` boxes but enforced file missing (`missing`) or symbol absent (`partial`) | `1` | Flags gap regardless of `- [x]` checkboxes |
| Bad | Unsafe/malformed marker (`contradicts`) or out-of-scope changed file vs plan `Owns` (`unrequested`) | `1` | Reports exact category; appends section if `--append-to` set |
| Error | Symlink/hardlink spec, `--append-to` outside `.vibe/work/`, invalid UTF-8, or bad `--base` | `2` | Fails closed without mutating any file |

## Acceptance Criteria

- [ ] `src/vibe/core/converge.py` implements `run_convergence_audit`, `append_remediation_report`, and gap classification (`missing`, `partial`, `contradicts`, `unrequested`) using stdlib + existing `vibe.core` helpers only.
- [ ] Unit tests in `tests/unit/test_converge.py` prove checkboxes are ignored, all 4 categories trigger (`exit 1`), converged runs leave `--append-to` untouched (`exit 0`), append preserves prior bytes verbatim, and symlink/hardlink/outside-`.vibe/work/`/invalid-base paths fail with `exit 2`.
