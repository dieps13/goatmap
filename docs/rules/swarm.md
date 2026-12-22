# Swarm & Worktree Rules

Source policy: [RULES.md](../../RULES.md) and [AGENTS.md](../../AGENTS.md).

## 1. Workspace Isolation & Ownership

- Run parallel writing workers in isolated workspaces (`workspace:"share"` in native `/swarm` or `invoke_subagent`).
- When testing from a clean ref while the main working tree is dirty, create a separate worktree with `git worktree add <dir> -b <branch> <base>`.
- Assign strictly disjoint file ownership before fan-out so workers never edit the same file.
- Run read-only reviewers and verifiers in `workspace:"inherit"`.

## 2. Running Checks Inside Worktrees (Windows / Shared `.venv`)

- Gitignored `.venv/` and `.vibe/work/` are absent in fresh worktrees.
- Run all checks from the worktree root using `<main-repo>\.venv\Scripts\`:
  - `ruff.exe check .`
  - `pyright.exe --venvpath <main-repo>`
  - `tach.exe check`
  - `pytest.exe -q` with `PYTHONPATH=<worktree>\src` (confirm imports resolve under `<worktree>\src`, not `<main-repo>\src` via editable install).

## 3. Handoff, Ledger & Cleanup

- Lock `<main-repo>\.vibe\work\<release>\<work-id>\plan.md` before fan-out. `plan.md` is immutable after approval and MUST omit `- **Status:**`.
- Record the 7-line header (`Plan`, `Plan-SHA`, `Member`, `Actor`, `Result`, `Commit`, `Checks`) with `Plan-SHA` = `sha256(plan.md)[:8]` in every `<= 50`-line run summary under `runs/YYYY-MM-DD_<actor>.md`.
- Verify derived state (`PENDING`, `IN_PROGRESS`, `STALE`, `DONE`) with `.venv\Scripts\vibe.exe doctor --work` instead of editing `plan.md`.
- Copy or integrate worker edits into `<main-repo>` before killing workers or running `git worktree remove <dir>`.
- Run all active checks fresh plus a read-only Two-Stage Review on the merged tree.
- Stop at the Human Review Gate; never run `git commit` or `git push` without explicit human approval.

## 4. Worker & Review Discipline

- **Bounded worker scope:** Treat the kickoff brief as the full acceptance bar; execute only the assigned scope and note pre-existing base issues in one line instead of adding unrequested gates or refactors.
- **Unbiased fresh-context review:** Hand read-only reviewers only the contract and diff (omitting author claims or self-justifications) and require inspecting callers outside the diff.
- **Positive instructions:** Phrase worker briefs and checklists as concrete steps to perform (positive recipes) rather than bare prohibitions.

## 5. Enforcement

- Enforced by human review during v0.1.
- Promote recurring failures into `.vibe/checks/*.py` or dedicated worktree helpers only if dogfooding proves repeated friction.
