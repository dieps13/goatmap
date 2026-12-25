# Standards & Checks Catalog

`gmap init` keeps `goat/craft/` minimal by scaffolding only `_template.md`, with zero hard links from `LAWS.md` or `TRAIL.md`. Copy only the playbooks and automated checks your repository actually needs from `catalog/` in the GoatMap repository.

## Opt-In Craft Playbooks (`catalog/craft/` -> `goat/craft/`)

Every file is a zero-link leaf document (`<= 30` lines) with `## When to Use`, `## Standard`, and `## Verification`. Drop any file into `goat/craft/` or edit it freely without breaking `markdown-dag`.

| File | Group | Purpose |
| :--- | :---: | :--- |
| `commit.md` | Common | Conventional Commits, atomic slices, staged diff review, human approval |
| `testing.md` | Common | Two-imagined-edits behavior tests, independent expected values, Prove It Fails, real components over mocks, strict exit `0`/`1`/`2` |
| `review.md` | Common | Clean checkout check, stripped-rationale findings with severity, mutation probes, blast-radius ladder, fix-scoped re-reviews, open rejected human threads |
| `architecture.md` | Common | Two-shape sketch, six stateful properties, minimize reader load, idempotency, subtract before adding, `Consumes:`/`Produces:` plan contracts |
| `writing.md` | Common | Rule-to-check lifecycle, match form to failure, trigger-only `## When to Use`, canonical naming, pure ASCII budgets |
| `decisions.md` | Common | Plain-language decision prompts with trade-offs, reversibility, recommendation |
| `swarm.md` | Common | Separate before serializing shared state, flat orchestration (`<= 1`), file-path handoffs, fan-out vs debate topology, stripped-rationale reviewers |
| `definition-of-done.md` | Common | Standing project-wide ship bar distinct from per-task acceptance criteria |
| `security.md` | Common | Boundary validation, `shell=False`, path containment, untrusted data rule |
| `citations.md` | `lab` | Canonical `author2024keyword` citekeys across `literature/{sources.bib,findings/,archive/}` |
| `experiments.md` | `lab` | Immutable `data/raw/`, manifest checksums, one-way `scripts/` & `notebooks/ -> src/`, benchmark vetting, `>= 5` alternating trials with median and range |
| `notebooks.md` | `lab` | Output-stripped `.ipynb` hygiene, thin analysis notebooks, plots to `artifacts/` |

Example copy command:

```powershell
Copy-Item path\to\goat-map\catalog\craft\testing.md goat\craft\
Copy-Item path\to\goat-map\catalog\craft\commit.md goat\craft\
```

## Opt-In Checks (`catalog/checks/` -> `goat/gear/`)

All catalog checks use Python `>= 3.11` standard library only, run with `shell=False`, and return strict exit codes (`0` pass, `1` blocking violation, `2` tool/parse error). Copy any script into `goat/gear/` so full `gmap check` runs it automatically.

| Script | Scope | What It Catches |
| :--- | :---: | :--- |
| `floor_guard.py` | Diff | Newly added `# noqa`, `# type: ignore`, `@ts-ignore`, `@ts-expect-error`, `eslint-disable`, or bare `except: pass` (never echoes source lines) |
| `bib_citekey_parity.py` | `lab` | Paper notes under `literature/findings/<citekey>.md` missing from `literature/sources.bib` |
| `ipynb_clean.py` | `lab` | Tracked or non-ignored `.ipynb` files retaining cell outputs or execution counts |
| `one_way_src_boundary.py` | `lab` | Python modules in `src/` importing directly from `scripts` or `notebooks` |

Example copy and run:

```powershell
Copy-Item path\to\goat-map\catalog\checks\floor_guard.py goat\gear\
gmap check --only gear-checks
```
