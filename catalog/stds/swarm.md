# Parallel Swarm Standard

## When to Use

Read when two or more agents or contributors edit the repository concurrently.

## Standard

- Separate before serializing shared state: assign strictly disjoint `Owns:` files and isolated `git worktree` checkouts; two writers editing different fields of one file is still shared mutation.
- Keep orchestration flat (depth `<= 1`): no router personas, no worker spawning sibling workers or sub-reviewers, and no paraphrasing middle layers.
- Hand briefs, diffs, and reports as file paths instead of pasting accumulated session history into worker prompts.
- Match topology to task: parallel subagent fan-out for independent verdicts on a known artifact; competing-hypothesis debate for ambiguous root-cause investigation.
- Group dependent work into ordered waves, bound workers to the approved brief, and dispatch fresh-context reviewers with `contract + diff + callers outside the diff`, stripping author rationale.

## Verification

Inspect `git status`, `gmap status`, and run `gmap check` on the integrated tree.
