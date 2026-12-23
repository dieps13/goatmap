# SPEC: Zero-Search Codebase Symbol Map (`vibe map`)

- **Status:** Accepted
- **Release:** [v0.2](../../releases/v0-2.md)
- **ADR:** [2026-12-23 Multi-Slice DAG, Local Attach, and Map](../../../decisions/2026-12-23-v0-2-dag-local-attach-and-map.md)

## Scope

### In Scope
- 4th top-level CLI command: `vibe map [--budget <bytes>] [--no-fence]`.
- Deterministic stdlib extension-based regex extraction of top-level symbol identifiers (no stack plugins, no AST runtime deps).
- Shared-folder prioritization, adaptive per-folder symbol caps, strict UTF-8 byte budget enforcement, and content-hash nonce fences.

### Out of Scope
- Full semantic/type resolution (stays with LSP/MCP).
- Indexing gitignored files, `.vibe/`, binary files, or files outside the repository root.
- Writing cache files to disk or invoking network services.

## Contract

- **CLI interface:**
  - `vibe map [--budget <bytes>] [--no-fence]` supporting global `-C <dir>`, `--json`, `--non-interactive`, `--debug`.
  - Default `--budget` is `2048` bytes; MUST be a strict integer in `[256, 65536]` (otherwise exit `2`).
- **File discovery & safety:**
  - MUST run inside a git repository (`exit 2` with `GitError` otherwise).
  - Discover candidate files via `git ls-files -z --cached --others --exclude-standard` with environment overrides `GIT_LITERAL_PATHSPECS=0` and `GIT_ICASE_PATHSPECS=0` for consistent cross-OS matching.
  - Exclude `.vibe/` and `.git/` segments.
  - Validate every read path via `ensure_within_root` (single read with hardlink check before binary probe and UTF-8-SIG decode); fail closed on symlinks, junctions, and hardlinks (`SafetyError`, `exit 2`). Skip binary files (containing `\x00` in the first 8192 bytes) and non-UTF-8 source files gracefully.
- **Supported extension regex tables (stdlib `re`, top-level identifier names only, never raw source lines):**
  - `.py`: `class`, `def`, `async def`.
  - `.ts`, `.tsx`, `.js`, `.jsx`, `.mjs`, `.cjs`: `function`, `class`, `interface`, `type`, `enum` (with optional `export` / `default` / `async`).
  - `.go`: `func` (including receiver methods), `type <Name> struct|interface`.
  - `.rs`: `fn`, `struct`, `enum`, `trait`, `type` (with optional `pub` / `async`).
  - `.java`, `.cs`: `class`, `interface`, `enum`, `record`, `struct`.
  - `.c`, `.h`, `.cpp`, `.hpp`: `struct`, `class`, `enum`, `typedef`.
- **Ranking, adaptive caps, and byte budget:**
  - Group symbols by POSIX parent directory (`.` for repo root).
  - Prioritize directories containing any shared-code segment matching `util|helper|lib|common|shared|core|model|schema|api` (case-insensitive) ahead of other directories; break ties deterministically by POSIX path order.
  - Adaptive per-folder symbol cap: keep at most `3` unique symbols per file when a folder has `<= 8` mapped files, and at most `1` symbol per file when a folder has `> 8` mapped files.
  - Enforce `len(body.encode("utf-8")) <= budget`; when omitting remaining files/folders due to budget, append deterministic suffix `... (+N more)` while keeping total body bytes `<= budget`.
- **Output formats:**
  - Default text output wraps the body in a deterministic content-hash nonce fence:
    ```text
    <<<VIBE_MAP:<12-hex-sha256>>>
    <mapped body>
    <<<END_VIBE_MAP:<12-hex-sha256>>>
    ```
    where `<12-hex-sha256>` is `sha256(body.encode("utf-8")).hexdigest()[:12]`. If the body contains that marker, retry with `sha256(body.encode("utf-8") + f":{n}".encode("ascii")).hexdigest()[:12]` for increasing `n >= 1` until absent.
  - `--no-fence` prints the mapped body directly without fence markers.
  - `--json` emits one ASCII-only JSON object (`ensure_ascii=True`) with keys:
    `{schema_version: 1, status: "pass", exit_code: 0, stage: "map", nonce, budget_bytes, truncated, entries: [{path, symbols}]}`.

## Invariants & Failure Modes

- Output contains ONLY normalized POSIX relative paths and identifier names (never raw code lines, comments, or secret values).
- Pure read-only command: zero disk writes, zero `shell=True`, deterministic order across Windows and POSIX.
- Non-git directory, invalid `--budget`, or symlink/junction/hardlink on a candidate file MUST fail closed with exit `2`.

## Verification Matrix

| Case | Input / Scenario | Expected Exit | Expected Behavior |
| :--- | :--- | :---: | :--- |
| Good | Multi-language repo (`.py`, `.ts`, `.go`, `.rs`) with `core/` and `misc/` | `0` | `core/` ranked first, body `<= 2048` bytes, valid content-hash nonce fence |
| Good | Folder with 10 `.py` files containing 5 functions each | `0` | Adaptive cap emits at most `1` symbol per file |
| Good | `vibe map --budget 512 --json` on large repo | `0` | Valid single-object ASCII JSON with `truncated: true` and body `<= 512` bytes |
| Good | `vibe map --no-fence` | `0` | Omits `<<<VIBE_MAP:...>>>` delimiters |
| Error | `vibe map` outside git repo | `2` | Fails closed with `GitError` |
| Error | `vibe map --budget 64` or `--budget 999999` | `2` | Fails closed with CLI usage error |
| Error | Candidate source file is a symlink or hardlink | `2` | Fails closed with `SafetyError` |

## Acceptance Criteria

- [x] `vibe map` extracts deterministic symbol identifiers across all listed extensions using stdlib `re` only (CLI `vibe map` subcommand wiring completes in Slice 4).
- [x] Shared-folder prioritization, adaptive caps (`3`/file vs `1`/file at `> 8` files), `<= budget` UTF-8 enforcement, and content-hash nonce fences are covered by unit tests.
- [x] Symlink/hardlink refusal, non-git refusal, invalid `--budget`, `--no-fence`, and `--json` schema all pass with strict `0`/`2` exit codes (CLI `vibe map` subcommand wiring completes in Slice 4).
