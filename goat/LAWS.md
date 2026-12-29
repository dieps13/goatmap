# Mandatory Repository Rules

Shared vocabulary: [LEGEND.md](LEGEND.md). Style: [text-style.md](craft/text-style.md).

## 1. Autonomy, Authorization, and Scope

- Run `baa status` and check the active git branch/worktree before Gate 1; declare `Branch/Worktree | Track | Spec/ADR | Protected files?`.
- Follow 2-Gate Batch Autonomy: obtain Gate 1 batch alignment before editing, execute approved waves autonomously to green verification, stop early only if blocked or needing a new decision, and pause at Gate 2 for final review and commit approval.
- Never run `git commit`, `git push`, or destructive git operations without explicit human approval ([commit.md](craft/commit.md)).
- Never pass `--allow-protected` or set `GOAT_ALLOW_PROTECTED=1` without explicit human approval of the protected file diff (`goat/config.toml`, `goat/LAWS.md`, `.githooks/*`, `tach.toml`, `pyproject.toml`).
- Never pass `--allow-main` or set `GOAT_ALLOW_MAIN=1` without explicit human approval when `[git].protect_branches` is active.
- Present structured trade-offs whenever asking the user to decide ([decisions.md](craft/decisions.md)).

## 2. Architecture and Runtime Boundaries

- Keep zero runtime dependencies and no Python package build layer in `pyproject.toml`; Python `>= 3.11` stdlib only.
- Enforce one-way `tach.toml` boundaries: `goatmap.core` and `goatmap.assets` have zero internal imports; `goatmap.gates` imports only `goatmap.core`; `goatmap.cli` orchestrates `assets`, `core`, and `gates` via public exports.
- Never weaken `tach.toml`, `pyproject.toml` lint rules, or test assertions to silence a failing check.

## 3. Cross-Platform Safety and Security

- Reconfigure `sys.stdout` and `sys.stderr` to UTF-8 (`errors="replace"`) at CLI entry; emit ASCII tags only (`[PASS]`, `[FAIL]`, `[ERR]`, `[SKIP]`).
- Use `pathlib.Path` and explicit `encoding="utf-8"` / `encoding="utf-8-sig"` on all file I/O.
- Never use `subprocess(..., shell=True)` or `os.system` (Ruff `S602`, `S604`, `S605`).
- Refuse symlinks, reparse points, and unsafe hardlinks on managed files.
- Never echo secret values or raw matched source lines; report `rule` and `file:line` only.
- Keep strict CLI exit codes: `0` pass, `1` blocking violation, `2` config, tool, or safety error (never mask `2` as `0`).

## 4. Context DAG, Budgets, and `goat/camp/` Laws

- Respect the 5-layer one-way Markdown DAG and zero cycles; never link into `goat/map/rfcs/{threads,open}/` or `goat/tracks/`.
- Stay within `goat/config.toml` budgets (`AGENTS.md <= 80`, `LAWS.md <= 100`, `TRAIL.md <= 120`, `LEGEND.md <= 100`, each `< 20,000` bytes).
- Keep `goat/map/rfcs/` non-normative: folder (`threads/`, `open/`, `promoted/`, `rejected/`) is the sole status; omit `- **Status:**` lines and implement only from specs/ADRs.
- Keep `goat/map/adrs/` append-only: supersede prior decisions with a new dated ADR file.
- Keep `goat/camp/` CLI-only and strictly whitelisted to `logs/*.log` and `cache/*.json`; never store notes or work artifacts there.
- Keep all repo source, tests, templates, and English docs pure ASCII with zero emojis ([testing.md](craft/testing.md)).

## 5. Anti-Rationalization

| Excuse | Required Action |
| :--- | :--- |
| "Change is tiny; skip tests." | Any branch, loop, parser, or trust boundary gets a test. |
| "Only edited one file; skip checks." | Run `ruff`, `pyright`, `tach`, `pytest`, and `baa check` fresh before claiming done. |
| "Add `# noqa` or `# type: ignore`." | Fix the root cause unless the human approves a suppression. |
| "Edit `tach.toml` to allow import." | Respect the boundary or propose an ADR for approval first. |
| "Only edited Markdown." | Still run `baa check --only markdown-dag` and verify budgets and anchors. |
| "Stash notes in `goat/camp/`." | Use `goat/map/rfcs/threads/` for discussions, `rfcs/open/` for ideas, or `goat/tracks/` for task history. |
