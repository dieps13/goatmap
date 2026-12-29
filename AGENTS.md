<!-- goat:start -->
# Show Me The Goat Agent Instructions

## Mandatory Session Boot

1. Always read at session start: `AGENTS.md`, [goat/LAWS.md](goat/LAWS.md), [goat/TRAIL.md](goat/TRAIL.md), and [goat/LEGEND.md](goat/LEGEND.md).
2. Run `.venv\Scripts\python.exe skills/goat-trail/scripts/baa.py status`, `git branch --show-current`, and `git status --short` before Gate 1 or editing files.
3. Read on demand: relevant files under `goat/map/specs/`, `goat/map/adrs/`, and `goat/craft/`.
4. Do not preload `goat/map/rfcs/` or `goat/camp/` unless requested; rely on `baa status` for active `goat/tracks/`.
5. Setup and human overview live in `README.md`.

## Harness Architecture

- Package flow (`tach.toml`, one-way): `goatmap.cli` -> `{goatmap.assets, goatmap.core, goatmap.gates}` -> `goatmap.core` (`goatmap.core` and `goatmap.assets` depend on nothing internal; Python `>= 3.11` stdlib only).
- Governance root: `goat/{config.toml,LAWS.md,TRAIL.md,LEGEND.md,craft/,map/,tracks/,gear/,camp/}` (`--local` keeps everything inside `goat/`).
- Pre-commit hook: `.githooks/pre-commit` runs `skills/goat-trail/scripts/baa.py check --fast` (and honors `GOAT_ALLOW_PROTECTED=1`).
- Never store active task state in `AGENTS.md`; inspect derived state from `goat/tracks/` and git with `baa status`.

## Verification Commands

| Check | Command |
| :--- | :--- |
| Lint and security rules | `.venv\Scripts\ruff.exe check .` |
| Strict static types | `.venv\Scripts\pyright.exe` |
| Package boundaries | `.venv\Scripts\tach.exe check` |
| Unit and E2E tests | `.venv\Scripts\pytest.exe -q` |
| Project status and tracks | `.venv\Scripts\python.exe skills/goat-trail/scripts/baa.py status` |
| Fast pre-commit checks | `.venv\Scripts\python.exe skills/goat-trail/scripts/baa.py check --fast` |
| Full self-hosted checks | `.venv\Scripts\python.exe skills/goat-trail/scripts/baa.py check` |

## Working Rules

- Execute work in **2-Gate Batch Autonomy** per [goat/TRAIL.md](goat/TRAIL.md): Gate 1 approves the batch plan, execution runs autonomously to green checks, and Gate 2 approves delivery and any commit.
- Never run `git commit`, `git push`, or destructive git commands without explicit human authorization.
- Keep `src/`, `tests/`, and English docs pure ASCII with zero emojis.
- Report exact commands run, observed exit codes, what was skipped, and any remaining risk.
<!-- goat:end -->
