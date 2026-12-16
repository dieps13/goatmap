# SPEC: Core Runtime & Cross-Platform Safety

- **Status:** Accepted
- **Release:** [v0.1](../../releases/v0-1.md)
- **ADR:** [v0.1 Architecture and Boundaries](../../../decisions/2026-12-16-v0-1-architecture-and-boundaries.md)

## Scope

### In Scope
- Package module hierarchy and `tach.toml` boundary constraints under `src/vibe/`.
- Zero-dependency stdlib runtime constraints and centralized rebrand constants.
- Safe filesystem primitives, `.vibe/manifest.json` ledger, read-only git helpers, and Windows/PTY safety invariants.

### Out of Scope
- Stack-specific command execution (covered by [Plugin Contract](../plugins/contract.md)).
- Repository rule content checked by gates (covered by `docs/specs/features/gates/`).

## Contract

- **One-way package boundaries (`tach.toml`):**
  - `vibe` (`__init__.py`): MUST export `__version__`, `CLI_NAME = "vibe"`, `CONFIG_FILENAME = "vibe.toml"`, and `STATE_DIR = ".vibe"`. All runtime banners and state paths MUST derive from these constants so private codename `vibe` can be rebranded cleanly before open-sourcing.
  - `vibe.core` (`depends_on = []`): MUST contain only stdlib-backed domain models (`ExitCode`, `Finding`, `GateResult`), `vibe.toml` config loader (`tomllib`), safe filesystem primitives, `.vibe/manifest.json` SHA-256 ledger, and read-only git helpers.
  - `vibe.gates` (`depends_on = ["vibe.core"]`): 5 core gates + gate runner.
  - `vibe.plugins` (`depends_on = ["vibe.core"]`): declarative stack contract, external command runner, bundled `python` pack.
  - `vibe.cli` (`depends_on = ["vibe.core", "vibe.gates", "vibe.plugins"]`): `argparse` entry point and formatters.
- **Packaging:** Core MUST keep `dependencies = []` (Python `>= 3.11` stdlib only) and ship offline templates under `vibe.assets` via Hatchling `force-include`.

## Invariants & Failure Modes

All modules MUST enforce these 8 Day-1 defenses:
1. CLI startup MUST reconfigure `sys.stdout` and `sys.stderr` to UTF-8 (`errors="replace"`) and emit ASCII status tags (`[PASS]`/`[FAIL]`/`[ERR]`/`[SKIP]`).
2. Prompts MUST NEVER trigger via `stdin.isatty()` heuristics (agents allocate PTYs); commands MUST honor `--non-interactive` and `NO_COLOR`.
3. JSON/TOML readers MUST use `encoding="utf-8-sig"` and convert `UnicodeError` / `TOMLDecodeError` / `JSONDecodeError` into clean exit-`2` errors.
4. File writes MUST write to a temp file in the destination directory and atomically swap via `os.replace` with bounded retry backoff on Windows `EPERM`/`EBUSY`.
5. File classifiers MUST handle bare dotfiles explicitly (`Path(".env").suffix == ""`).
6. Repository operations MUST refuse symlinks (`is_symlink()`) and enforce lexical path containment before reading or writing managed files.
7. Subprocess invocations MUST NEVER use `shell=True` or `os.system` (enforced by Ruff `S602`, `S604`, `S605`).
8. Exit codes `0/1/2` MUST remain strict, and security/floor-guard outputs MUST NEVER echo raw secrets or source lines.

## Verification Matrix

| Case | Input / Scenario | Expected Exit | Expected Behavior |
| :--- | :--- | :---: | :--- |
| Good | Atomic write on valid UTF-8 target path | `0` | Retries transient `PermissionError` (`EPERM`) and writes cleanly |
| Good | UTF-8 stream output under `cp1252` Windows console | `0` | Replaces unencodable characters without `UnicodeEncodeError` |
| Error | Symlink or path-traversal target outside repo root | `2` | Refuses read/write cleanly before touching filesystem |
| Error | UTF-16 BOM / malformed `vibe.toml` | `2` | Surfaces actionable config error without stack trace |

## Acceptance Criteria

- [ ] `tach.toml` enforces exact one-way dependencies across `vibe.core`, `vibe.gates`, `vibe.plugins`, and `vibe.cli`.
- [ ] Unit tests cover UTF-16 BOM config failure, symlink refusal, lexical path escape, atomic write Windows `EPERM` retry, and UTF-8 `cp1252` stream safety.
