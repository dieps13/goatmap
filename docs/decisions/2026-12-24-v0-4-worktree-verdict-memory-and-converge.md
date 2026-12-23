# ADR: Conditional Worktree Guard, Patch-ID Verdict Reuse, Memory Vault, and Convergence Audit

- **Status:** Accepted
- **Date:** 2026-12-24
- **Promoted RFCs:** [Conditional Worktree & Branch Guard](../rfcs/promoted/2026-12-16-conditional-worktree-guard.md), [Rebase-Safe Verdict Carry-Over](../rfcs/promoted/2026-12-16-patch-id-verdict-reuse.md), [Scoped Markdown Memory Vault](../rfcs/promoted/2026-12-16-memory-vault.md), [Append-Only Post-Implementation Convergence Audit](../rfcs/promoted/2026-12-22-convergence-audit.md)

## Context

v0.3 delivered optional quality gates (`commit-check`, `shortcut-debt`, `spec-freshness`), directional threshold ratchets with expiring exceptions, LF line-ending doctor checks, and portable swarm/worktree starter templates. Four runtime, speed, and state gaps remain for multi-agent execution and post-slice verification:

1. Parallel or high-conflict edits still rely on prose rules in `docs/rules/swarm.md` rather than mechanical worktree/branch guards, safe worktree classification, and `$MAIN_ROOT`-first cleanup checks.
2. Rebasing a clean feature branch changes commit SHAs and forces redundant full check runs even when the underlying patch and config digest are identical.
3. Multi-session agents lose lightweight repo-specific notes across context compaction without a secret-scanned, size-bounded, untrusted-context memory store.
4. Checked-off acceptance boxes and run summaries create false confidence after multi-slice runs without a deterministic convergence audit checking real files and symbols against specs.

## Decision

1. Preserve zero runtime dependencies (`dependencies = []`, Python `>= 3.11` stdlib only) and the four one-way `tach.toml` packages (`vibe.core`, `vibe.assets`, `vibe.gates`, `vibe.cli`).
2. Expand the top-level CLI surface from 4 to 5 verbs (`init`, `check`, `doctor`, `map`, `memory`), reaching and holding the `<= 5` verb budget.
3. **Conditional Worktree & Branch Guard (`vibe.core.worktree`, optional `worktree-guard` gate, `vibe doctor --worktree [--review-base <ref>]`):**
   - Detect linked worktrees canonically via `git rev-parse --path-format=absolute --git-dir --git-common-dir` plus a submodule guard (`--show-superproject-working-tree`).
   - Keep small solo edits (`<= 2` dirty/untracked files) low-friction on the active branch; block (`exit 1`, `worktree-main-blocked`) on `main`/`master` in the main worktree when `--parallel` is declared, `> 2` files are dirty/untracked, or multiple concurrent `READY`/`IN_PROGRESS` work items exist.
   - Classify worktrees from `git worktree list --porcelain` (`main`, `harness-owned` matching `.claude/worktrees/`, `.codex/worktrees/`, `.gemini/antigravity-cli/worktrees/` which MUST never be mutated or suggested for removal, `wip` dirty/unmerged, `scratch` clean merged/detached), enforce `$MAIN_ROOT`-first cleanup checks, and build deterministic `BASE..HEAD` review packages (`git merge-base --is-ancestor`).
4. **Rebase-Safe Verdict Carry-Over (`vibe.core.verdict_cache`, `vibe check --reuse-verdict`):**
   - Cache passing check verdicts under gitignored `.vibe/tmp/verdicts/<digest>.json`, keyed by `git patch-id --stable` of `git diff --full-index --no-ext-diff <base>..HEAD` plus `stage`, `base_ref`, `vibe_version`, and `config_digest` (SHA-256 of active `vibe.toml`, `tach.toml`, `pyproject.toml`, `.vibe/checks/*.py`, and `gates.enabled`/`commands`).
   - Fail closed (execute checks normally) on dirty working trees (staged, unstaged, or non-ignored untracked files), unborn HEAD, corrupt cache JSON, symlink/hardlink cache files, or any patch/base/config mismatch.
   - Reject `--reuse-verdict` combined with `--record` or `--expect-fail` (`exit 2`) so recorded evidence is always freshly executed.
5. **Scoped Markdown Memory Vault (`vibe.core.memory`, `vibe memory {add,recall,supersede,history,doctor}`):**
   - Store plain Markdown with frontmatter under `.vibe/memory/project/` (gitignored; verify ignored via `git check-ignore` before writing) and `.vibe/memory/team/` (tracked).
   - Use create-only immutable IDs (`supersede` creates a new entry with `supersedes: <old-id>`, `history` walks the chain cycle-safely); omit raw body from write acknowledgements; block secrets and hidden/bidirectional Unicode on both write and read.
   - Enforce `MAX_MEMORY_ENTRY_BYTES = 4096` and `DEFAULT_RECALL_TOKEN_BUDGET = 2000` tokens (`8000` bytes); apply a conservative relevance floor so off-topic queries return 0 entries; wrap untrusted recall output in content-hash nonce fences (`<<<VIBE_MEMORY:<hash12>>>>`).
   - Fail closed (`INCOMPLETE`, `exit 1`) when any stored entry is malformed, oversized, secret-bearing, or unreadable, and `exit 2` on symlink, hardlink, or path-traversal attempts.
6. **Append-Only Convergence Audit (`vibe.core.converge`, `vibe doctor --converge <spec> [--plan <plan.md>] [--base <ref>] [--append-to <path>]`):**
   - Treat `- [x]` checkboxes and run summaries as non-evidence; inspect real files and symbol definitions on disk against spec `<!-- enforced: path::symbol -->` markers, optional plan `Owns` files and tests, and optional diff vs `--base`.
   - Classify gaps into exact 4 categories (`missing`, `partial`, `contradicts`, `unrequested`).
   - Leave all files byte-for-byte untouched when converged (`exit 0`); when gaps exist (`exit 1`), optionally append a traceable remediation block to `--append-to` (restricted inside `.vibe/work/`) without mutating prior history.

## Consequences

- Parallel multi-agent sessions gain mechanical branch/worktree protection while small solo edits stay frictionless.
- Clean rebased branches can verify unchanged passing check verdicts without redundant full runs, while recorded evidence stays strictly fresh.
- Agents gain a bounded, secret-checked, prompt-injection-fenced cross-session memory store under the 5th and final top-level CLI verb (`memory`).
- Post-slice convergence audits catch spec/code gaps directly from disk instead of trusting checkboxes or author summaries.
- Three RFCs remain in `docs/rfcs/open/` (`ci-workflow-security-gate`, `skills-lsp-mcp-language-adapters` for v0.5, and `public-rebrand` for pre-launch).
