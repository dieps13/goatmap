# SPEC: Rebase-Safe Verdict Carry-Over (`git patch-id`)

- **Status:** Accepted
- **Release:** [v0.4](../../releases/v0-4.md)

## Scope

### In Scope
- Rebase-safe verdict caching in `vibe.core.verdict_cache` keyed by `git patch-id --stable`, stage, base ref, Vibe version, and active config digest.
- Strict fail-closed invalidation on dirty trees, unborn HEAD, corrupt cache JSON, symlinks/hardlinks, and any patch/base/config change.
- CLI integration via `vibe check --reuse-verdict` (Slice 5), rejecting `--reuse-verdict` alongside `--record` or `--expect-fail` (`exit 2`).

### Out of Scope
- Caching failing (`exit 1`) or error (`exit 2`) verdicts.
- Sharing verdict caches across remotes or bypassing fresh execution when `--record` is specified.

## Contract

Follows shared exit codes in [CLI Contract](cli-contract.md) and safety invariants in [Runtime Safety](runtime-safety.md):
- **Cache path:** Store verdict JSON files under gitignored `.vibe/tmp/verdicts/<key_sha256>.json` (create directories safely under `ensure_within_root`; atomic write).
- **Eligibility (`compute_verdict_key`):**
  - Require a valid git repo, non-unborn `HEAD`, valid commit `<base_ref>`, and clean working tree (`git status --porcelain` empty, including untracked non-ignored files).
  - Compute diff via `git diff --full-index --no-ext-diff <base_ref>..HEAD` and pipe bytes into `git patch-id --stable` (no `shell=True`). Empty diff yields stable sentinel `"empty"`.
  - Compute `config_digest` as SHA-256 over canonical sorted bytes/existence of active `vibe.toml` (or `.vibe/vibe.toml`), `tach.toml`, `pyproject.toml`, `.vibe/checks/*.py`, and serialized `config.gates.enabled` + `config.commands` (refusing symlinks/hardlinks).
  - Combine `(schema_version=1, stage, base_ref, patch_id, config_digest, vibe_version=__version__)` into SHA-256 `cache_key`.
- **Store & Lookup:**
  - `store_verdict(...)` writes ONLY passing (`exit 0`) stage runs with no symlink/hardlink at target path.
  - `lookup_verdict(...)` verifies schema version, exact `cache_key`, `stage`, `base_ref`, `patch_id`, `config_digest`, `vibe_version`, and `exit_code == 0`.
  - Any dirty tree, corrupt JSON, missing field, type mismatch, or key mismatch returns `None` (cache miss -> run checks normally).
  - Symlink/hardlink/reparse point at cache dir or entry raises `SafetyError` (`exit 2`).

## Invariants & Failure Modes

- Rebasing a clean commit onto a new base that keeps the exact patch and config digest produces the same `cache_key` and hits the cache.
- Changing any line of the diff, any protected config, any `.vibe/checks/*.py` script, `stage`, `base_ref`, or `vibe_version` MUST miss the cache.
- Dirty working trees MUST never hit or write cached verdicts.
- `--reuse-verdict` combined with `--record` or `--expect-fail` MUST fail closed with `exit 2`.

## Verification Matrix

| Case | Input / Scenario | Expected Exit | Expected Behavior |
| :--- | :--- | :---: | :--- |
| Good | Pass stored on feature branch, branch rebased onto new commit with identical patch & config | `0` | Lookup returns cached passing verdict |
| Good | Dirty tree, altered patch, altered `vibe.toml`/`.vibe/checks/*.py`, or corrupt cache JSON | `0` | Fails closed (returns miss `None`) so checks re-run |
| Bad | Attempting to store non-zero `exit_code` | `2` / refused | Raises `ConfigError` / refuses caching non-pass verdicts |
| Error | Symlink/hardlink cache file, invalid `<base_ref>`, or non-git directory | `2` | Raises `SafetyError` / `GitError` |

## Acceptance Criteria

- [ ] `src/vibe/core/verdict_cache.py` implements `compute_verdict_key`, `lookup_verdict`, and `store_verdict` with strict fail-closed validation and zero runtime dependencies.
- [ ] Unit tests in `tests/unit/test_verdict_cache.py` prove rebase cache hit, patch/config/check-script/stage/version invalidation, dirty-tree & unborn-HEAD miss, corrupt-JSON miss, non-pass store refusal, and symlink/hardlink/invalid-base `exit 2` errors.
