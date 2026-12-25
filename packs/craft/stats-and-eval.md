# Statistics and Evaluation Standard

## When to Use

Read when interpreting statistical outputs, choosing evaluation metrics, or verifying experiment reproducibility.

## Standard

- Report exact p-values together with effect sizes, confidence intervals, and test assumptions; apply multiple-comparison correction (Bonferroni or Benjamini-Hochberg) when running more than 3 tests.
- Screen results for common statistical fallacies: Simpson's paradox, ecological or collider bias, base-rate neglect, survivorship bias, look-elsewhere p-hacking, and causal claims from observational data.
- Run a simple baseline first, keep the final test split locked until final evaluation, and pick metrics matching class balance and real error cost.
- Declare reproducibility tolerance explicitly: deterministic runs require exact match (`0` diff), stochastic runs target `< 5%` symmetric relative diff, and hardware-sensitive GPU runs target `< 10%` (never compare wall-clock timing across machines).
- Report noisy or under-evidenced gains as `inconclusive` instead of cherry-picking a favorable seed.

## Verification

Confirm reported metrics include spread or effect size, key fallacies were screened, and re-run outputs fall within the declared tolerance.
