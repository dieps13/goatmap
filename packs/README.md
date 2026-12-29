# Show Me The Goat Craft & Gear Packs

Pack only the gear the climb requires. `baa init` scaffolds a minimal `goat/craft/_template.md` so repositories start light; copy individual playbooks and automated checks from here only when your workflow actually needs them.

## How to Install Items

- **Craft playbooks:** copy `packs/craft/<name>.md` -> `goat/craft/<name>.md`
- **Automated checks:** copy `packs/checks/<name>.py` -> `goat/gear/<name>.py`

### Install with Your AI Agent (Prompt)

```text
Read https://github.com/dieps13/show-me-the-goat/blob/main/packs/README.md, inspect this repo, propose a Gate 1 plan, copy only matching packs/craft and packs/checks items without overwriting existing rules, and verify by running baa check and reporting exit codes.
```

<sub>Always review the Gate 1 plan before copying files, and prefer a pinned release tag over <code>main</code> once tagged.</sub>

Every playbook under `packs/craft/` is pure ASCII, concise, and contains zero outbound Markdown links (safe to drop directly into the leaf `goat/craft/` layer). Every script under `packs/checks/` uses Python `>= 3.11` standard library only and exits `0` (pass), `1` (blocking violation), or `2` (tool/config error).

## Recommended Starter Sets

- **Software (`specs`) starter:** `text-style.md`, `naming.md`, `debugging.md`, `commit.md`, `testing.md`, `review.md` plus `floor_guard.py` (add `no_local_paths.py` when hardcoded paths are a risk).
- **Research (`briefs`/`literature`) starter:** `text-style.md`, `env-and-config.md`, `citations.md`, `survey.md`, `data-hygiene.md`, `experiments.md` plus `bib_citekey_parity.py`, `archive_naming.py`, and `one_way_src_boundary.py` (add `ipynb_clean.py` if using notebooks).

## Craft Playbooks (`packs/craft/` -> `goat/craft/`)

### Common Engineering

| Playbook | Purpose |
| :--- | :--- |
| [architecture.md](craft/architecture.md) | Two-shape sketch, stateful invariants, minimize reader load, idempotency |
| [commit.md](craft/commit.md) | Conventional Commits, atomic slices, staged diff review, human approval |
| [debugging.md](craft/debugging.md) | Reproduce first, inspect callers, root-cause fixes, regression tests |
| [decisions.md](craft/decisions.md) | Plain-language trade-offs, reversibility, and single recommendation |
| [definition-of-done.md](craft/definition-of-done.md) | Standing project-wide ship bar distinct from task acceptance criteria |
| [env-and-config.md](craft/env-and-config.md) | No hardcoded secrets or local paths, `.env.example`, fail-fast startup |
| [naming.md](craft/naming.md) | ASCII filenames without spaces, `YYYY-MM-DD-<slug>.md`, no junk names |
| [review.md](craft/review.md) | Clean checkout, stripped-rationale findings, severity, mutation probes |
| [security.md](craft/security.md) | Boundary validation, `shell=False`, path containment, untrusted data |
| [swarm.md](craft/swarm.md) | Disjoint `Owns:` briefs, isolated worktrees, flat depth, no worker commits |
| [testing.md](craft/testing.md) | Behavior tests, independent expected values, Prove It Fails, real code |
| [text-style.md](craft/text-style.md) | No emojis or icons, ASCII status tags, English code/docs, UTF-8/LF |
| [writing.md](craft/writing.md) | Rule-to-check lifecycle, match form to failure, trigger-only headings |

### Research (`briefs` / `literature`)

| Playbook | Purpose |
| :--- | :--- |
| [academic-writing.md](craft/academic-writing.md) | Claim-strength ladder, protected hedges, consistent terms, acronyms |
| [citations.md](craft/citations.md) | Readable `YYYY_FirstAuthor_ShortTitle.pdf` archive naming and citekeys |
| [data-hygiene.md](craft/data-hygiene.md) | Split-before-transform leakage guard, immutable `data/raw/`, manifests |
| [experiments.md](craft/experiments.md) | One-way `scripts/` & `notebooks/` -> `src/`, benchmark vetting, trials |
| [notebooks.md](craft/notebooks.md) | Output-stripped `.ipynb` hygiene, thin notebooks, plots to `artifacts/` |
| [stats-and-eval.md](craft/stats-and-eval.md) | Exact p/effect size/CI, fallacy screen, `0%`/`5%`/`10%` reproducibility |
| [survey.md](craft/survey.md) | Prioritize Q1 then top venues, 2-3 year recency, logged search criteria |

## Automated Checks (`packs/checks/` -> `goat/gear/`)

| Script | Scope | What It Catches |
| :--- | :---: | :--- |
| [floor_guard.py](checks/floor_guard.py) | Diff | Newly added lint suppressions or empty `except: pass` stubs |
| [no_emoji.py](checks/no_emoji.py) | Common | Emojis or decorative icons while allowing UTF-8 localized text |
| [no_emoji_ascii.py](checks/no_emoji_ascii.py) | Common | Emojis or non-ASCII bytes outside localization paths |
| [no_local_paths.py](checks/no_local_paths.py) | Common | Hardcoded user-specific local filesystem paths in code/config |
| [archive_naming.py](checks/archive_naming.py) | Research | Bad `literature/archive/` `[topic/]PDF` names or missing/invalid `- **Archive:**` metadata |
| [bib_citekey_parity.py](checks/bib_citekey_parity.py) | Research | Finding notes missing matching citekeys in `literature/sources.bib` |
| [ipynb_clean.py](checks/ipynb_clean.py) | Research | `.ipynb` files retaining cell outputs or execution counts |
| [one_way_src_boundary.py](checks/one_way_src_boundary.py) | Research | Python modules in `src/` importing from `experiments`, `labs`, `scripts`, or `notebooks` |
| [work_item_guard.py](checks/work_item_guard.py) | Common | `> 2` changed/untracked files under `src/` or `skills/` without an active track |

After copying scripts into `goat/gear/`, run `baa check` to execute them automatically under `gear-checks`.
