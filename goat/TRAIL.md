# Repository Process

Laws: [LAWS.md](LAWS.md). Terms: [LEGEND.md](LEGEND.md).

## 1. 2-Gate Batch Autonomy

Show Me The Goat uses two human decision gates per batch instead of pausing after every tiny edit:

1. **Gate 1 (Batch Alignment):** Run `baa status` and check the active git branch/worktree first. Present `Branch/Worktree | Track | Spec/ADR | Protected files?`, batch scope, disjoint worker ownership (if parallel), and verification commands. Start editing once the human approves the batch.
2. **Autonomous Execution:** Execute approved waves end-to-end (implement, test, run checks, fix regressions, run internal review) all the way to green verification without stopping for routine progress checks. Stop early only when blocked, hitting the 3-Fix Breaker, needing a protected-file change, or facing a new architectural decision ([decisions.md](craft/decisions.md)).
3. **Gate 2 (Delivery Review & Commit):** Present the concise summary, exact verification commands and exit codes, skipped items, remaining risks, and proposed Conventional Commit grouping ([commit.md](craft/commit.md)). Commit or push only after explicit approval.

## 2. Branch and Worktree Discipline

| Branch Pattern | When to Use | Isolation |
| :--- | :--- | :--- |
| `fix/<slug>` | Targeted bug fix or small patch | Branch from `main`; avoid direct edits on protected branches |
| `feat/<slug>` | Multi-file feature, refactor, or build batch | Branch from `main` (or dedicated `git worktree` for parallel work) |
| `spike/<slug>` | Throwaway experiment or prototype | Branch or worktree; keep out of `main` until promoted via ADR/spec |

## 3. Trail Recording Rules

At Gate 1, declare one line before editing: `Trail: RFC [none/open/thread] | ADR [none/new] | Spec/Brief [none/update] | Track [tiny/build/debug]`. Once approved, update every declared artifact before writing code:

- **Routine Q&A:** never write chat logs into `goat/`.
- **`rfcs/threads/` (opt-in):** write only when the user asks or confirms a one-line prompt after a deep open discussion.
- **`rfcs/open/` / `rejected/`:** deferred or declined ideas; skip `rfcs/` when a decision is approved immediately.
- **`adrs/`:** context, decision, and consequences; multi-option comparisons are optional.
- **Closing receipts:** run `baa check --record <track>/<id>` (full check, clean `dirty == 0` commit for `Commit: <HEAD>`) instead of hand-writing `Result: pass`.

## 4. Work Sizing

| Track | When to Use | Artifact Path |
| :--- | :--- | :--- |
| **Tiny** | 1-2 file edit, no architecture shift | Direct edit + targeted test; no `goat/tracks/` entry required |
| **Build** | Feature, refactor, or multi-file batch | `goat/tracks/build/<work-id>/{plan.md, runs/YYYY-MM-DD_<actor>.md}` |
| **Debug** | Bug investigation or audit | `goat/tracks/debug/<YYYY-MM-DD-slug>/{issue.md, steps/YYYY-MM-DD_<type>_<actor>.md}` |

Rules for `goat/tracks/`:

- Keep `plan.md`, `issue.md`, `runs/*.md`, and `steps/*.md` append-only.
- Omit any hand-written `Status:` header from `plan.md` and `issue.md`; run `baa status` to derive current states.
- Record `Plan-SHA` (`sha256(plan.md)[:8]`), `Result` (`pass`/`fail`/`partial`), `Actor`, and `Commit` in each run summary (`<= 50` lines).
- Use debug step types `repro`, `hypothesis`, `fix`, `verified`, or `wontfix`.

## 5. Decision Ladder

Before adding code, stop at the first rung that fully solves the task:

1. Does it need to exist? Skip unrequested options and abstractions.
2. Already in this codebase? Reuse it.
3. Python standard library? Use it.
4. Already installed dev tool? Use it.
5. Readable one-liner? Use it.
6. Otherwise, write the minimum clean code that handles edge cases.

Never cut trust-boundary validation, data-loss error handling, Windows/UTF-8 safety, security, or explicit user scope.

## 6. Quality Loops

- **Prove It Fails:** Every new check or non-trivial rule includes tests proving both pass (exit `0`) and real failure (exit `1` or `2`) ([testing.md](craft/testing.md)).
- **Evidence Before Assertions:** Never claim a task passed without running verification fresh and checking full output and exit codes.
- **Two-Stage Review:** Check spec compliance first (contract vs diff), then code quality, security, and callers outside the diff.
- **3-Fix Breaker:** After 3 failed fix attempts on the same failure, stop patching, re-examine root cause and architecture, and report findings.
- **Review -> Permanent Check:** Promote recurring review mistakes into `goat/gear/*.py` instead of adding prose reminders.

## 7. Multi-Agent Waves

For parallel tasks with strictly disjoint ownership, follow [swarm.md](craft/swarm.md):

- If `baa status` shows `dirty > 0` or another active track on the current branch, open a new branch or `git worktree` instead of editing over an active working tree.
- Coordinator owns Gate 1 alignment, creating worktrees before spawning workers, freezing shared contracts first, serializing heavy host checks, wave integration, running `baa check --record <track>/<id>` after rebase/integration (or setting `[git].commit_check = "tracked"`), merged-tree verification, escalating design/protected-file conflicts, and Gate 2 presentation.
- Workers own strictly disjoint file sets, never run bare `git stash pop`, `drop`, or `clear` (use WIP commits; stash is shared across worktrees), never write outside their worktree via absolute paths or mutate a shared main `.venv`, and report exact edits and checks run.
- Reviewers run read-only with fresh context, checking the contract, diff, and callers outside the diff.

## 8. Closing a Batch

1. Run `ruff`, `pyright`, `tach`, `pytest`, `baa status`, and `baa check` fresh on the merged tree.
2. Inspect `git status` and `git diff` to verify only intended files changed and no secrets or temporary files remain.
3. Deliver the Gate 2 summary with exact commands, exit codes, what was skipped, and remaining risk.
4. Keep commits atomic and Conventional Commits compliant once authorized ([commit.md](craft/commit.md)).
