# Vibe Agent Instructions

## Start a Session

1. Read this file, [RULES.md](RULES.md), and [TERMS.md](TERMS.md).
2. Active release spec: read [docs/specs/releases/v0-2.md](docs/specs/releases/v0-2.md) before planning or implementing any v0.2 slice, and open only the `docs/specs/features/` files needed for that slice.
3. Read other files in `docs/decisions/` or `docs/specs/` only when changing architecture.
4. Do **not** preload `docs/rfcs/`, `.vibe/work/`, or `.vibe/refs/` at session start; open them only when explicitly requested.
5. Inspect existing code and test output before proposing edits; never assume docs outrank code.

## Harness Flow

```text
Session Start:
  AGENTS.md (router) -> RULES.md (hard laws)
                     -> TERMS.md (framework vocabulary)
                     -> docs/specs/ (contracts, on-demand)
                     -> docs/decisions/ (ADRs, when changing arch)
                     -> docs/rules/ (topic rules, on-demand)
                     -x docs/rfcs/, .vibe/work/, .vibe/refs/ (do NOT preload)

Enforcement:
  .githooks/pre-commit -> vibe check | vibe doctor
    reads/checks: vibe.toml, .vibe/manifest.json, .vibe/checks/*.py, tach.toml, docs/**
    packages: vibe.cli -> {vibe.assets, vibe.core, vibe.gates} -> vibe.core
```

## Before You Write Code

1. Identify every caller, test, fixture, config, and public export touched by the change.
2. For bug fixes: `grep` every caller of the touched function and fix the root cause once in shared code.
3. Apply the 6-rung decision ladder — stop at the first rung that fully solves the task:
   - Does it need to exist? Skip unrequested options and abstractions.
   - Already in this codebase? Reuse it.
   - Python standard library? Use it (`vibe.core` is stdlib-only).
   - Already installed dev tool? Use it.
   - Readable one-liner? Use it.
   - Otherwise: write the minimum clean code that handles edge cases.
4. **Never cut:** trust-boundary validation, data-loss error handling, Windows/UTF-8 safety, security, or explicit user scope.

## Execution Loop

- Keep changes in small vertical slices reviewed by the human maintainer.
- Skip multi-page planning for 1–2 file edits; store non-trivial slice plans and concise run summaries (`<= 50` lines) in gitignored `.vibe/work/<release>/<work-id>/{plan.md, runs/YYYY-MM-DD_<actor>.md}`, and record architectural shifts as a new ADR in `docs/decisions/`.
- **Write before locking:** Always create slice `plan.md` file(s) on disk for human inspection before asking to lock a plan or start coding; never conflate `docs/specs/` (SPEC) with `.vibe/work/.../plan.md` (Slice Plan) (see [TERMS.md](TERMS.md)).
- For parallel multi-agent or worktree runs, follow [docs/rules/swarm.md](docs/rules/swarm.md).
- **Decision prompts:** Whenever asking the user to choose between options, follow [docs/rules/decisions.md](docs/rules/decisions.md).
- **Prove it fails:** Every new gate or non-trivial rule must include tests proving both valid pass (exit `0`) and real failure (exit `1` or `2`).
- **Evidence before assertions:** Never claim a task or check passed without running the verification commands fresh and reading full output and exit codes.
- **Two-Stage Review:** Verify spec compliance first, then code quality and boundary cleanliness.
- **3-Fix Breaker:** After 3 failed fix attempts on the same bug, stop patching and re-examine the architecture.
- **Review to Permanent Check:** Convert recurring review mistakes into a `.vibe/checks/*.py` check instead of adding prose.

## Architecture & Enforcers

| Rule | Mechanical Enforcer |
| :--- | :--- |
| Code style, imports, no `shell=True` (`S602–S605`) | `.venv\Scripts\ruff.exe check .` |
| Strict static types across `src/` and `tests/` | `.venv\Scripts\pyright.exe` |
| One-way package boundaries (`core` <- `gates`, `assets` <- `cli`) | `.venv\Scripts\tach.exe check` |
| Behavior & regression tests (`good` + `bad` fixtures) | `.venv\Scripts\pytest.exe -q` |
| Self-hosted harness checks (active from Slice 3) | `.venv\Scripts\vibe.exe check` |

## Finish a Task

1. Run all active verification commands above; report exact commands and observed exit codes.
2. Never run `git commit` or `git push` without explicit human approval; when authorized to commit, follow [docs/rules/commit.md](docs/rules/commit.md).
3. End your reply with 1–2 lines stating what was skipped/not checked and any remaining risk.
