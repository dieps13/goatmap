# Code Review Standard

## When to Use

Read before reviewing a diff or PR, running adversarial probes, or responding to code review feedback.

## Standard

- Confirm a clean checkout (`git status --short` empty, expected `HEAD`) before running review probes.
- Review independently from `contract + diff + callers outside the diff`, stripping author rationale; never pre-judge findings.
- Require a concrete failing case, `file:line`, smallest fix, skip impact, and severity (`Critical`, `Required`, `Optional`, `Nit`); zero findings is a valid verdict.
- Probe high-risk branches by inverting one added condition (mutation probe) and push safety claims down the confidence ladder (`asserted -> file:line -> traced impossible -> test/script -> running app`).
- Keep re-reviews fix-scoped (prior findings plus regressions in the fix diff only); log unrelated observations as non-blocking notes.
- Verify external suggestions against real code and scope; push back with technical evidence instead of performative agreement.
- Leave rejected human threads open for reply; resolve fixed threads and automated review threads.

## Verification

Confirm every `Critical` and `Required` finding is resolved or recorded with an explicit ruling, and `vibe check` passes fresh.
