---
name: vibe-harness
description: Run Vibe deterministic harness checks, doctor diagnostics, symbol maps, and memory operations safely across agent sessions.
license: MIT
compatibility: Requires Python 3.11 or newer and the vibe CLI installed in the active environment.
metadata:
  owner: vibe-maintainers
  schema: agentskills-v1
allowed-tools: Bash Read Grep
---

# Vibe Harness Workflow

Use this skill when working inside a repository governed by `vibe.toml`. It routes agents to Vibe's deterministic CLI commands while keeping context small and exit codes strict.

## Core Rules

1. Respect strict exit codes: `0` means pass, `1` means blocking violation, and `2` means tool, config, or invocation error. Never mask exit `2` as `0`.
2. Start by checking repository status and running `vibe doctor` before editing guarded files.
3. Run `vibe check --stage fast` during edit loops and `vibe check --stage full` before handing off a slice.
4. Keep changes within the approved slice scope and leave protected configuration files (`vibe.toml`, `.githooks/*`, `tach.toml`, `pyproject.toml`) untouched unless explicitly approved.
5. Pass `--json` and `--non-interactive` when consuming command output programmatically.

## Detailed Command Reference

See [commands](references/commands.md) for the complete verb list, common flags, and verification workflow.

## Session Finish Checklist

- Re-run all relevant checks fresh and report exact commands with exit codes.
- Do not commit or push changes without explicit human approval.
- Note any skipped checks or remaining risks in one or two lines.
