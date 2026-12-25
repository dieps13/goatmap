# Architecture Standard

## When to Use

Read before designing a new subsystem, stateful workflow, public interface, or structural refactor.

## Standard

- Sketch two distinct shapes (types, signatures, module boundaries) before coding; pick the one where each state has one owner, each task has one path, and callers know the least.
- Name six properties for stateful logic: State, Transitions, Preconditions, Postconditions, Invariants, and Liveness; make illegal states unrepresentable in types.
- Minimize reader load: inline single-caller wrappers, shrink state scope (`return > local > field > module > global`), and derive values instead of syncing copies.
- Make state-changing operations idempotent: compute diffs from current state and write via temp path plus atomic rename.
- Subtract before adding: remove dead code first; avoid speculative abstractions before a second caller while keeping deliberate boundaries (storage, external I/O) explicit from day one.
- Declare `Consumes:` and `Produces:` interfaces plus top implied failure modes in `plan.md` before implementation.

## Verification

Run module boundary checks, strict type checking, and tests exercising state transitions and failure modes.
