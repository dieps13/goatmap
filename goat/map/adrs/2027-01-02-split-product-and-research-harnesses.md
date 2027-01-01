# ADR: Split Product (`show-me-the-goat`) and Scientific Research (`goat-beyond-the-obvious`) Harnesses

- **Status:** Accepted
- **Date:** 2027-01-02
- **Supersedes:** [Composable Capabilities (`[capabilities]`) and `rnd` Preset](2026-12-29-composable-capabilities-and-rnd-preset.md) (retires combined product + research scope after `v0.9.0`), [Pure Plugin-First Distribution and Composable Capabilities Config](2026-12-30-pure-plugin-and-capabilities-config.md) (splits `briefs` and `literature` out of `show-me-the-goat` starting in `v1.0`)

## Context

Maintaining both software product engineering and scientific research inside one repository forces awkward compromises in framing, tracks, templates, and verification semantics:

- Software engineering centers on `Abstract` (Essence, Problem, Solution, Cost, Trade-off, Non-Goals) -> `Technical` (Atomic + Systemic), `build`/`debug` tracks, and binary `pass`/`fail` verification.
- Scientific research centers on Phenomenon, Gap, RQs, Hypotheses and Kill Criteria, Theory/Protocol, Threats to Validity, `survey`/`lab`/`deliver`/`debug` tracks, verifiable citations, and `confirmed`/`disproved`/`inconclusive` outcomes.

Existing research repositories (`sriprj`, `recon`) already work cleanly on the `v0.9.0` baseline (PR #19 merged on `main`), which keeps `specs`, `briefs`, and `literature` intact. Meanwhile, the planned next-generation core primitives (Typed Links, content-hash `STALE` propagation, compact metadata indexing, and dialogue auto-structuring) belong to one proven engine design rather than being engineered twice.

## Decision

1. **Split into two independent zero-dependency Python `>= 3.11` stdlib repositories** (with no shared runtime `goat-core` package):
   - **`show-me-the-goat` (`SMTG`):** 100% product and software engineering governance starting in `v1.0`.
   - **`goat-beyond-the-obvious` (`GBTO`):** dedicated scientific research harness (*"Go beyond the obvious."* -> *"That's exactly what the Goat does."*).
2. **Execute the split in three ordered phases (Option 1):**
   - **Phase 1 - Freeze baseline:** Tag `show-me-the-goat v0.9.0` on `main` as the immutable baseline preserving `specs`, `briefs`, and `literature` for existing research projects.
   - **Phase 2 - Design and prove `SMTG v1.0` first:** Build and validate the product-only two-layer architecture (`Abstract` 6 fields -> `Technical: Atomic + Systemic`), Typed Links, content-hash `STALE` propagation, metadata indexing, and dialogue auto-structuring in `show-me-the-goat`, where deterministic tests and compilers supply clear pass/fail ground truth (and where the same primitives also inform `let-the-goat-lead`).
   - **Phase 3 - Build `GBTO` on the proven core:** Port the mature `v1.0` graph, `STALE`, and verification core alongside `v0.9.0` research templates, packs, and checks into `goat-beyond-the-obvious` under disjoint plugin, skill, and CLI identifiers, then specialize for research-native framing and Claim-to-Evidence traceability.

## Alternatives Considered

- **Immediate `GBTO v0.1.0` fork before `SMTG v1.0` (Option 2):** Gives two separated repositories sooner, but forces porting the new graph/`STALE` engine a second time once `SMTG v1.0` stabilizes and locks `GBTO` identifiers before the new core is proven.
- **Design `GBTO` research architecture before `SMTG v1.0` (Option 3):** Only wins if a research project urgently blocks on features beyond `v0.9.0`; dialectical research relations (`contradicts`, `evidenced_by`, `inconclusive`) are harder to validate first than deterministic software contracts.
- **Shared runtime `goat-core` dependency:** Reduces low-level duplication (`fs.py`, `git_utils.py`) but violates the zero-runtime-dependency plugin contract and couples two diverging DAG/track domains across a third repository.

## Consequences

- Existing research projects (`sriprj`, `recon`) remain stable on `SMTG v0.9.0` with no forced migration.
- The next-generation graph, `STALE`, indexing, and auto-structuring engine is designed and verified once in `SMTG v1.0` before being ported to `GBTO`.
- `goat-beyond-the-obvious` remains in bootstrap (`README.md` and mascot) until `SMTG v1.0` core primitives settle.
- Low-level infrastructure fixes (`fs.py`, `git_utils.py`) will be ported manually between the two independent repositories after Phase 3.
- Follow-up ADRs will lock `SMTG v1.0` directory layout, Typed Link schemas, auto-structuring rules, and `GBTO` plugin/skill/CLI identifiers.
