# Definition of Done

## When to Use

Read before declaring a feature, bug fix, or release ready for final handoff.

## Standard

- Correctness: task acceptance criteria pass at runtime with both pass and fail tests covering edge cases.
- Quality: names reveal intent, no duplicated logic or dead code, changes stay scoped, lint and types pass.
- Integration: callers outside the diff, configs, and backward compatibility are checked.
- Documentation: user-facing behavior, specs, and lasting ADRs match current code.
- Ship-readiness: security boundaries reviewed, rollback path noted, human approval obtained before commit or release.

## Verification

Run `gmap check` fresh in the final turn and confirm zero errors or unexplained skips.
