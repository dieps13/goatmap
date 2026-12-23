# SPEC: Scoped Markdown Memory Vault

- **Status:** Accepted
- **Release:** [v0.4](../../releases/v0-4.md)

## Scope

### In Scope
- Plain Markdown memory vault with YAML-like key/value frontmatter under `.vibe/memory/project/` (gitignored) and `.vibe/memory/team/` (tracked) in `vibe.core.memory`.
- Create-only immutable IDs with explicit `supersede` links and cycle-safe `history` traversal.
- Secret/hidden-Unicode rejection on write and read, `.gitignore` verification for `project` scope, byte/token budgets, conservative relevance floor, nonce-fenced recall output, and fail-closed `doctor`.
- CLI wiring under the 5th top-level verb `vibe memory {add,recall,supersede,history,doctor}` (Slice 5).

### Out of Scope
- Semantic vector embeddings, SQLite/external databases, or automatic LLM memory synthesis.
- Executing instructions stored in memory (memory is strictly untrusted context).

## Contract

Follows shared exit codes in [CLI Contract](cli-contract.md) and safety invariants in [Runtime Safety](runtime-safety.md):
- **Scopes & storage:**
  - `project`: `.vibe/memory/project/<id>.md` (MUST be gitignored; verify via `git check-ignore -q` before writing and fail closed if not ignored).
  - `team`: `.vibe/memory/team/<id>.md` (intended to be tracked in git).
- **Frontmatter & immutability:**
  - Required keys: `id`, `scope` (`project|team`), `created_utc` (ISO-8601 UTC), `tags` (comma-separated lowercase tokens), `supersedes` (prior ID or `none`).
  - IDs are immutable create-only (`YYYYMMDDTHHMMSSffffffZ-<slug>-<hash6>`); never overwrite an existing entry file.
  - `supersede_memory(...)` creates a new entry referencing `supersedes: <old-id>` and rejects missing targets or cross-scope tampering.
  - `memory_history(...)` walks `supersedes` links and detects cycles (`ConfigError` / `INCOMPLETE`).
- **Budgets & security:**
  - `MAX_MEMORY_ENTRY_BYTES = 4096` per entry (UTF-8).
  - `DEFAULT_RECALL_TOKEN_BUDGET = 2000` tokens (`8000` bytes max recall payload).
  - Reject known secret patterns (AWS key, GitHub token, private key, JWT, API token) and hidden/bidirectional Unicode control characters on BOTH write and read without echoing secret text or raw bodies in write acks or error messages.
  - Recall excludes superseded entries (only active heads), scores by normalized keyword/tag overlap, applies a conservative relevance floor (`>= 1` non-stopword query match and score `>= 0.25`) so off-topic queries return 0 entries, and wraps recall output in content-hash nonce fences (`<<<VIBE_MEMORY:<hash12>>>>` / `<<<END_VIBE_MEMORY:<hash12>>>>`).
- **Fail-closed `doctor_memory`:**
  - Inspect every `.md` entry in both scopes plus `.gitignore` coverage for `.vibe/memory/project/`.
  - Return `INCOMPLETE` (`exit 1`) on malformed frontmatter, oversized entry, secret/hidden-Unicode finding, broken/cyclic `supersedes` chain, or unignored `project` scope.
  - Raise `SafetyError` (`exit 2`) on symlinks, junctions, hardlinks, path traversal, or invalid UTF-8.

## Invariants & Failure Modes

- Write acknowledgements return entry `id`, `scope`, and `path` only; raw entry bodies are never echoed on write.
- Stored memory is untrusted data, never executable policy; recall text is nonce-fenced and sanitized against embedded fake closing fences.
- No third-party YAML library; frontmatter uses strict stdlib line parsing.

## Verification Matrix

| Case | Input / Scenario | Expected Exit | Expected Behavior |
| :--- | :--- | :---: | :--- |
| Good | Add entry to ignored `project` scope and `team` scope, recall matching topic | `0` | Write ack omits body; recall returns nonce-fenced active entry within budget |
| Good | Off-topic recall query | `0` | Relevance floor filters all entries (returns empty result) |
| Good | `supersede` entry and query `history` | `0` | Active recall returns only new head; `history` returns full ordered chain |
| Bad | Secret/hidden-Unicode write, unignored `project` scope, oversized entry (`> 4096` bytes), or corrupt/cyclic vault on `doctor` | `1` | Rejects write without echoing secret; `doctor` reports `INCOMPLETE` |
| Error | Symlink/hardlink entry, path traversal ID, invalid UTF-8, or missing supersede target | `2` | Fails closed with `SafetyError` / `ConfigError` |

## Acceptance Criteria

- [x] `src/vibe/core/memory.py` implements `add_memory`, `supersede_memory`, `recall_memory`, `memory_history`, `doctor_memory`, and `format_memory_recall` using stdlib only.
- [x] Unit tests in `tests/unit/test_memory.py` cover both scopes, `.gitignore` enforcement, secret/hidden-Unicode rejection and no-body ack, immutability, `supersede`/`history` + cycle detection, entry/token budgets, relevance floor, nonce fence sanitization, fail-closed `doctor`, and symlink/hardlink/traversal/UTF-8 `exit 2` errors.
