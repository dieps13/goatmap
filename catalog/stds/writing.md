# Technical Writing Standard

## When to Use

Read when authoring or trimming agent rules, specs, ADRs, playbooks, or technical reports.

## Standard

- Classify every agent rule: delete prose restating code or types, encode mechanically checkable rules as scripts then delete duplicate prose, and retain only concise judgment calls.
- Match form to failure: hard prohibitions plus anti-rationalization tables for discipline; ordered positive recipes for output shape; structural slots for required fields; avoid vague nuance clauses.
- Keep `## When to Use` and index descriptions strictly to activation triggers; never summarize workflow steps inside a trigger line.
- Use one canonical name per concept; state concrete mechanisms, paths, and numbers instead of filler, praise openers, or metaphors.
- Keep repository English docs pure ASCII with zero emojis and within configured line and byte budgets.

## Verification

Run `gmap check --only markdown-dag` and confirm every retained rule addresses a concrete failure mode not already enforced by code or checks.
