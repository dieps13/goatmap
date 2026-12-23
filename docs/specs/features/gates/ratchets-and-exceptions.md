# SPEC: Directional Threshold Ratchets and Expiring Exceptions

- **Status:** Accepted
- **Release:** [v0.3](../../releases/v0-3.md)

## Scope

### In Scope
- Optional `[[gates.ratchets]]` and `[[gates.exceptions]]` configuration tables in `vibe.toml`.
- Directional threshold evaluation (`min` / `max`) with anti-circularity tier ranking (`external > project > suite`).
- Expiring exception validation integrated into `floor-guard` and tightening/deletion exceptions integrated into `config-protection`.
- Reservation of optional core gate IDs (`commit-check`, `shortcut-debt`, `spec-freshness`) against `[commands]` collisions in `vibe.core.config`.

### Out of Scope
- Editing threshold configs automatically or managing exceptions outside `vibe.toml`.
- Weakening non-ratchet config protection rules or allowing `--allow-config-change` bypasses without human approval.

## Contract

Follows shared exit codes and output formatting in [CLI Contract](../core/cli-contract.md) and safety invariants in [Runtime Safety](../core/runtime-safety.md):
- **Reserved optional gate IDs:** `OPTIONAL_CORE_GATES = ("commit-check", "shortcut-debt", "spec-freshness")` are valid in `gates.enabled` and rejected when duplicated by `[commands]` IDs.
- **`[[gates.ratchets]]` schema:**
  - `id`: non-empty unique string (no leading/trailing spaces).
  - `file`: normalized POSIX relative path (no `..`, backslashes, drive prefix, or absolute path).
  - `pattern`: valid regex containing exactly one capturing group matching a numeric value (int or float).
  - `direction`: `"min"` (tightening means `new >= old`, loosening means `new < old`) or `"max"` (tightening means `new <= old`, loosening means `new > old`).
  - `tier`: `"external"`, `"project"`, or `"suite"` (anti-circularity rank: `external > project > suite`).
- **`[[gates.exceptions]]` schema:**
  - `id`: non-empty unique string (matching a ratchet `id` or `floor:<rule>:<path>` waiver ID).
  - `owner`: non-empty string.
  - `reason`: non-empty string.
  - `expiry`: strict ISO calendar date `YYYY-MM-DD`.
- **Directional evaluation (`gates/ratchets.py`):**
  - Compare base (`<base>` or `HEAD`) file content vs current working-tree content (rejecting symlinks/hardlinks).
  - Evaluate ratchets ordered by anti-circularity tier (`external`, then `project`, then `suite`).
  - Tightening passes silently; equal values pass silently.
  - Loosening fails (`exit 1`, rule `ratchet-loosened`) unless an exception with matching `id` exists and `expiry >= today` (UTC date, injectable for tests).
  - Any exception with `expiry < today` fails (`exit 1`, rule `exception-expired`).
- **`floor-guard` integration:**
  - Evaluate declared ratchets and expiring exceptions during `run_floor_guard`.
  - Allow an active unexpired `floor:<rule>:<path>` exception to waive matching non-ratchet `floor-guard` findings while expired waivers still fail (`exception-expired`).
- **`config-protection` integration:**
  - Allow a modified protected config file when `allow_config_change` is false ONLY if:
    1. Every changed line in that file strictly matches a declared ratchet pattern with tightening direction (`min`: `new >= old`, `max`: `new <= old`), and the file's non-ratchet content is byte-identical; OR
    2. For `vibe.toml` (or `.vibe/vibe.toml`), the sole semantic change relative to base is removing one or more `[[gates.exceptions]]` entries (strict subset of prior exceptions, all other config fields identical).
  - Any mixed, loosening, malformed, or unrelated edit in a protected config file remains blocked (`protected-config-changed`, `exit 1`).

## Invariants & Failure Modes

- Invalid TOML types, duplicate ratchet/exception IDs, regexes without exactly one capturing group, invalid `direction`/`tier`, or invalid `expiry` dates MUST fail closed with `exit 2` (`ConfigError`).
- Redaction invariant: findings emit `id`, `path`, `rule`, and numeric direction/tier hint without echoing raw config secret values or arbitrary lines.
- Deleting an exception entry passes silently and never triggers `config-protection`.

## Verification Matrix

| Case | Input / Scenario | Expected Exit | Expected Behavior |
| :--- | :--- | :---: | :--- |
| Good | Raising `min` threshold (e.g. `80 -> 85`) or lowering `max` (`10 -> 8`) in protected config | `0` | Passes silently in both `floor-guard` and `config-protection` |
| Good | Deleting an entry from `[[gates.exceptions]]` in `vibe.toml` with no other edits | `0` | Passes silently in `config-protection` |
| Good | Loosening `min` (`80 -> 75`) backed by unexpired matching exception | `0` | Allowed while `expiry >= today` |
| Bad | Loosening `min` (`80 -> 75`) without matching exception | `1` | Fails with `ratchet-loosened` |
| Bad | Exception with `expiry < today` | `1` | Fails with `exception-expired` |
| Bad | Tightening line mixed with unrelated edit in protected config | `1` | Blocked by `protected-config-changed` |
| Error | Duplicate ratchet ID, regex with 0 or 2 capture groups, bad `expiry`, or invalid `tier` | `2` | Fails closed with `ConfigError` |

## Acceptance Criteria

- [ ] `src/vibe/core/config.py` validates `OPTIONAL_CORE_GATES`, `RatchetTier`, `RatchetRule`, and `ExceptionEntry` with strict schema checks (`exit 2`).
- [ ] `src/vibe/gates/ratchets.py` evaluates directional ratchets and expiring exceptions ordered `external > project > suite` with injectable `today`.
- [ ] `floor_guard.py` and `config_protection.py` integrate ratchets/exceptions per contract with passing, failing, and error unit tests.
