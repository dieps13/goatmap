<!-- vibe:start -->
# Vibe Agent Instructions

## Reading Order

1. Always read at session start: `AGENTS.md`, [vibe/RULES.md](vibe/RULES.md), [vibe/PROCESS.md](vibe/PROCESS.md), and [vibe/TERMS.md](vibe/TERMS.md).
2. Read on demand: relevant files under `vibe/docs/specs/`, `vibe/docs/adrs/`, and `vibe/docs/stds/`.
3. Do not preload `vibe/docs/rfcs/`, `vibe/works/`, or `vibe/tmp/` unless requested.
4. Setup and human overview live in `README.md`.

## Harness Architecture

- Package flow (`tach.toml`, one-way): `vibe.cli` -> `{vibe.assets, vibe.core, vibe.gates}` -> `vibe.core` (`vibe.core` and `vibe.assets` depend on nothing internal; Python `>= 3.11` stdlib only).
- Governance root: `vibe/config.toml`, `vibe/RULES.md`, `vibe/PROCESS.md`, `vibe/TERMS.md`, `vibe/docs/`, `vibe/works/`, `vibe/tools/checks/`, and CLI-owned `vibe/tmp/`.
- Pre-commit hook: `.githooks/pre-commit` runs `vibe check --fast` (and honors `VIBE_ALLOW_PROTECTED=1`).
- Never store active task state in `AGENTS.md`; inspect derived state from `vibe/works/` and git with `vibe status`.

## Verification Commands

| Check | Command |
| :--- | :--- |
| Lint and security rules | `.venv\Scripts\ruff.exe check .` |
| Strict static types | `.venv\Scripts\pyright.exe` |
| Package boundaries | `.venv\Scripts\tach.exe check` |
| Unit and E2E tests | `.venv\Scripts\pytest.exe -q` |
| Project status and works | `.venv\Scripts\vibe.exe status` |
| Fast pre-commit checks | `.venv\Scripts\vibe.exe check --fast` |
| Full self-hosted checks | `.venv\Scripts\vibe.exe check` |

## Working Rules

- Execute work in **2-Gate Batch Autonomy** per [vibe/PROCESS.md](vibe/PROCESS.md): Gate 1 approves the batch plan, execution runs autonomously to green checks, and Gate 2 approves delivery and any commit.
- Never run `git commit`, `git push`, or destructive git commands without explicit human authorization.
- Keep `src/`, `tests/`, and English docs pure ASCII with zero emojis.
- Report exact commands run, observed exit codes, what was skipped, and any remaining risk.
<!-- vibe:end -->
