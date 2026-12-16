# SPEC: <Feature Title>

- **Status:** Draft | Accepted | Implemented | Deprecated
- **Release:** `[vX.Y](../../releases/vX-Y.md)`

## Scope

### In Scope
- Concrete capability or subsystem boundary covered by this spec.

### Out of Scope
- Explicit non-goals deferred elsewhere to prevent scope creep.

## Contract

Use RFC 2119 keywords (`MUST`, `MUST NOT`, `SHOULD`) to specify CLI flags, schemas, exit codes, and external interfaces without locking internal implementation details.

## Invariants & Failure Modes

- Non-negotiable invariants (cross-platform safety, redaction, idempotency, symlink refusal).
- Explicit failure modes and recovery/error behavior.

## Verification Matrix

| Case | Input / Scenario | Expected Exit | Expected Behavior |
| :--- | :--- | :---: | :--- |
| Good | Valid minimal input | `0` | Succeeds with expected output |
| Bad | Deterministic rule violation | `1` | Emits `[FAIL]` with actionable fix |
| Error | Missing tool or malformed input | `2` | Fails closed without masking errors |

## Acceptance Criteria

- [ ] Concrete binary criterion 1
- [ ] Concrete binary criterion 2
