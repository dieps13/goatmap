# SPEC: custom-checks Gate

- **Status:** Accepted
- **Release:** [v0.1](../../releases/v0-1.md)

## Scope

### In Scope
- Deterministic discovery and execution of project-specific Python verification scripts under `.vibe/checks/*.py`.

### Out of Scope
- Arbitrary shell scripts, interactive scripts, or custom plugin manifests.

## Contract

Follows [CLI Contract](../core/cli-contract.md) and runs in `--stage full` (or explicitly via `--gate custom-checks`):
- **Discovery:** MUST discover `.vibe/checks/*.py` sorted lexicographically by filename. When `.vibe/checks/` does not exist or contains no `.py` files, the gate MUST pass (`0`).
- **Execution:** MUST run each script using `subprocess.run([sys.executable, str(script)], shell=False, timeout=30)` with repository root as working directory.
- **Exit mapping:** Script exit `0` MUST map to pass (`0`), exit `1` MUST map to blocking failure (`1`), and any other non-zero exit code, timeout, or OS error MUST map to error (`2`).

## Invariants & Failure Modes

- MUST refuse symlinked check scripts and enforce repository path containment per [Runtime Safety](../core/runtime-safety.md) (exit `2`).
- MUST NOT invoke scripts via `shell=True` or swallow timeouts (`30s` limit fails closed with exit `2`).

## Verification Matrix

| Case | Input / Scenario | Expected Exit | Expected Behavior |
| :--- | :--- | :---: | :--- |
| Good | Absent `.vibe/checks/` directory | `0` | Passes cleanly (`0` custom checks) |
| Good | `.vibe/checks/01_ok.py` exits `0` | `0` | Gate passes in filename order |
| Bad | `.vibe/checks/02_fail.py` exits `1` | `1` | Emits `[FAIL] custom-checks .vibe/checks/02_fail.py` |
| Error | Script exits `3`, times out (`>30s`), or is a symlink | `2` | Fails closed with `[ERR] custom-checks` |

## Acceptance Criteria

- [ ] Tests verify lexicographical order, missing-dir pass (`0`), script failure (`1`), non-1 exit / timeout (`2`), and symlink refusal (`2`).
- [ ] This repository hosts at least one real self-enforcing check in `.vibe/checks/` from Slice 4 onward.
