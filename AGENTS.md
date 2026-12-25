<!-- goatmap:start -->
# GoatMap Agent Instructions

## Reading Order

1. Always read at session start: `AGENTS.md`, [goat/RULES.md](goat/RULES.md), [goat/PROCESS.md](goat/PROCESS.md), and [goat/TERMS.md](goat/TERMS.md).
2. Read on demand: relevant files under `goat/docs/specs/`, `goat/docs/adrs/`, and `goat/docs/stds/`.
3. Do not preload `goat/docs/rfcs/`, `goat/works/`, or `goat/tmp/` unless requested.
4. Setup and human overview live in `README.md`.

## Harness Architecture

- Package flow (`tach.toml`, one-way): `goatmap.cli` -> `{goatmap.assets, goatmap.core, goatmap.gates}` -> `goatmap.core` (`goatmap.core` and `goatmap.assets` depend on nothing internal; Python `>= 3.11` stdlib only).
- Governance root: `goat/config.toml`, `goat/RULES.md`, `goat/PROCESS.md`, `goat/TERMS.md`, `goat/docs/`, `goat/works/`, `goat/tools/checks/`, and CLI-owned `goat/tmp/`.
- Pre-commit hook: `.githooks/pre-commit` runs `gmap check --fast` (and honors `GOATMAP_ALLOW_PROTECTED=1`).
- Never store active task state in `AGENTS.md`; inspect derived state from `goat/works/` and git with `gmap status`.

## Verification Commands

| Check | Command |
| :--- | :--- |
| Lint and security rules | `.venv\Scripts\ruff.exe check .` |
| Strict static types | `.venv\Scripts\pyright.exe` |
| Package boundaries | `.venv\Scripts\tach.exe check` |
| Unit and E2E tests | `.venv\Scripts\pytest.exe -q` |
| Project status and works | `.venv\Scripts\gmap.exe status` |
| Fast pre-commit checks | `.venv\Scripts\gmap.exe check --fast` |
| Full self-hosted checks | `.venv\Scripts\gmap.exe check` |

## Working Rules

- Execute work in **2-Gate Batch Autonomy** per [goat/PROCESS.md](goat/PROCESS.md): Gate 1 approves the batch plan, execution runs autonomously to green checks, and Gate 2 approves delivery and any commit.
- Never run `git commit`, `git push`, or destructive git commands without explicit human authorization.
- Keep `src/`, `tests/`, and English docs pure ASCII with zero emojis.
- Report exact commands run, observed exit codes, what was skipped, and any remaining risk.
<!-- goatmap:end -->
