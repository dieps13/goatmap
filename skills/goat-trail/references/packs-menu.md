# Show Me The Goat Packs Menu

Copy only what the repository needs from this plugin's `packs/` directory into the target repo:

- Playbooks: `packs/craft/<name>.md` -> `goat/craft/<name>.md`
- Automated checks: `packs/checks/<name>.py` -> `goat/gear/<name>.py`

## Recommended Starter Sets

- **Software (`specs`) starter:** `text-style.md`, `naming.md`, `debugging.md`, `commit.md`, `testing.md`, `review.md` plus `floor_guard.py` (and `no_local_paths.py` when hardcoding paths is a risk).
- **Research (`briefs`/`literature`) starter:** `text-style.md`, `env-and-config.md`, `citations.md`, `survey.md`, `data-hygiene.md`, `experiments.md` plus `bib_citekey_parity.py`, `archive_naming.py`, and `one_way_src_boundary.py` (add `ipynb_clean.py` if using notebooks).

## Craft Playbooks (`packs/craft/` -> `goat/craft/`)

| File | Group | Purpose |
| :--- | :---: | :--- |
| `text-style.md` | Common | No emojis or icons, ASCII status tags, English code/docs, UTF-8/LF |
| `naming.md` | Common | ASCII filenames without spaces, `YYYY-MM-DD-<slug>.md`, no junk names |
| `debugging.md` | Common | Reproduce first, inspect callers, root-cause fixes, regression tests |
| `env-and-config.md` | Common | No hardcoded secrets or local paths, `.env.example`, fail-fast startup |
| `commit.md` | Common | Conventional Commits, atomic slices, staged diff review, human approval |
| `testing.md` | Common | Behavior tests, independent expected values, Prove It Fails, real code |
| `review.md` | Common | Clean checkout, stripped-rationale findings, severity, mutation probes |
| `architecture.md` | Common | Two-shape sketch, stateful invariants, minimize reader load, idempotency |
| `writing.md` | Common | Rule-to-check lifecycle, match form to failure, trigger-only headings |
| `decisions.md` | Common | Plain-language trade-offs, reversibility, and single recommendation |
| `swarm.md` | Common | Disjoint `Owns:` briefs, isolated worktrees, flat depth, no worker commits |
| `definition-of-done.md` | Common | Standing project-wide ship bar distinct from task acceptance criteria |
| `security.md` | Common | Boundary validation, `shell=False`, path containment, untrusted data |
| `citations.md` | Research | Readable `YYYY_FirstAuthor_ShortTitle.pdf` archive naming and citekeys |
| `survey.md` | Research | Prioritize Q1 then top venues, 2-3 year recency, logged search criteria |
| `data-hygiene.md` | Research | Split-before-transform leakage guard, immutable `data/raw/`, manifests |
| `experiments.md` | Research | One-way `experiments/`, `labs/`, `scripts/`, `notebooks/ -> src/`, vetting, trials |
| `stats-and-eval.md` | Research | Exact p/effect size/CI, fallacy screen, `0%`/`5%`/`10%` reproducibility |
| `notebooks.md` | Research | Output-stripped `.ipynb` hygiene, thin notebooks, plots to `artifacts/` |
| `academic-writing.md` | Research | Claim-strength ladder, protected hedges, consistent terms, acronyms |

## Opt-In Checks (`packs/checks/` -> `goat/gear/`)

| Script | Scope | What It Catches |
| :--- | :---: | :--- |
| `floor_guard.py` | Diff | Newly added lint suppressions or empty `except: pass` stubs |
| `no_emoji.py` | Common | Emojis or decorative icons while allowing UTF-8 localized text |
| `no_emoji_ascii.py` | Common | Emojis or non-ASCII bytes outside localization paths |
| `no_local_paths.py` | Common | Hardcoded user-specific local filesystem paths in code/config |
| `bib_citekey_parity.py` | Research | Finding notes missing matching citekeys in `literature/sources.bib` |
| `archive_naming.py` | Research | Bad `literature/archive/` `[topic/]PDF` names or missing/bad `- **Archive:**` |
| `ipynb_clean.py` | Research | `.ipynb` files retaining cell outputs or execution counts |
| `one_way_src_boundary.py` | Research | Python modules in `src/` importing from `experiments`, `labs`, `scripts`, or `notebooks` |
| `work_item_guard.py` | Common | `> 2` changed/untracked `src/` or `skills/` files with no active track |
