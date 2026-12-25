# ADR: v0.3 Minimal Init Standards, Operational Rules, and Opt-In Catalog

- **Status:** Accepted
- **Date:** 2026-12-24
- **Supersedes:** [v0.3 Lab Briefs and Unified Refs Layout](2026-12-24-v0-3-lab-briefs-and-unified-refs.md) (makes `vibe/docs/stds/` opt-in via `_template.md` only, adds `catalog/`, and upgrades core `RULES`/`PROCESS` templates)

## Context

Previously `vibe init` scaffolded four opinionated files under `vibe/docs/stds/` in `prod` (`commit`, `decisions`, `swarm`, `testing`) and six in `lab` (adding `citations`, `experiments`), with hard Markdown links from `RULES.md` and `PROCESS.md` into those files. Teams that do not use parallel swarms or prefer different testing/commit conventions could not remove unused standard files without breaking `markdown-dag`.

Meanwhile, audits of `valley/refs` (`ponytail`, `superpowers`, `pstack`, `agent-skills`, `affaan-ecc`, `worldflowai-ecc`, `caveman`, `spec-kit`) and `100x-engineer-skill` highlighted operational wording that materially improves agent behavior (for example, `Never cut:`, Iron Law fresh verification with full-suite reporting, no inferred approvals or plan overwrites, spec-vs-code escalation, anti-sycophancy technical pushback, `attack the premise` before the 3-fix breaker, fix-scoped re-reviews, benchmark vetting, restartable sessions, 5-level escalation, bounded worker scope, and context guarding).

## Decision

1. **Minimal `vibe init` standards (`vibe/docs/stds/_template.md` only):**
   - Both `prod` and `lab` scaffold only `vibe/docs/stds/_template.md`.
   - Remove all hard links to `docs/stds/*.md` from `RULES.md.tmpl`, `PROCESS.md.tmpl`, `lab_RULES.md.tmpl`, and `lab_PROCESS.md.tmpl`; reference `` `vibe/docs/stds/` `` in backticks only so users can add, edit, or delete playbooks freely without breaking `markdown-dag`.
2. **Opt-in `catalog/` library (zero extra CLI commands, zero network):**
   - Ship 12 reusable, zero-link leaf playbooks under `catalog/stds/` (`commit`, `testing`, `review`, `architecture`, `writing`, `decisions`, `swarm`, `definition-of-done`, `security`, `citations`, `experiments`, `notebooks`).
   - Ship standalone stdlib-only check scripts under `catalog/checks/` (`floor_guard.py`, `bib_citekey_parity.py`, `ipynb_clean.py`, `one_way_src_boundary.py`), each tested with pass and fail fixtures and strict `0`/`1`/`2` exit codes.
   - Publish EN and VI catalog pages under `website/recipes/catalog.md` and `website/vi/recipes/catalog.md`.
3. **Operational rules embedded in core templates:**
   - Upgrade `RULES.md.tmpl`, `PROCESS.md.tmpl`, `lab_RULES.md.tmpl`, and `lab_PROCESS.md.tmpl` with concise operational rules within existing line and byte budgets (`RULES <= 80`, `PROCESS <= 100`), protected by keyword-invariant assertions in `tests/unit/test_assets.py`.

## Consequences

- Newly initialized repositories stay clean and never force unused playbooks like `swarm.md`.
- Users opt into only the standards and automated checks their repository needs by copying from `catalog/`.
- Vibe's CLI remains at exactly 3 commands (`init`, `status`, `check`) with zero runtime dependencies.
- Vibe's own repository governance files under `vibe/docs/stds/` and protected `vibe/RULES.md` stay untouched.
