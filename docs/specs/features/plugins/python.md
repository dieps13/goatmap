# SPEC: Bundled Python Stack Pack

- **Status:** Accepted
- **Release:** [v0.1](../../releases/v0-1.md)
- **Contract:** [Plugin Contract](contract.md)
- **ADR:** [v0.1 Architecture and Boundaries](../../../decisions/2026-12-16-v0-1-architecture-and-boundaries.md)

## Scope

### In Scope
- `vibe add python [--dry-run] [--force]` provisioning.
- Declarative `python` pack wrapping `ruff`, `tach`, `pyright`, and `pytest`.

### Out of Scope
- Installing Python packages or creating virtual environments (`venv`) automatically.
- Supporting non-Python stacks (`typescript`, `go`, `rust`).

## Contract

Implements the 6-field interface defined in [Plugin Contract](contract.md):
- **Tools & stages:**
  - `--stage fast`: `ruff check .` (style/safety, incl. `S602`/`S604`/`S605`) and `tach check` (`tach` chosen for Rust speed in fast checks, public-interface enforcement, and prebuilt Windows wheels).
  - `--stage full`: `fast` commands plus `pyright` (strict static types) and `pytest -q` (test suite).
- **`vibe add python [--dry-run] [--force]` MUST:**
  1. Enable `[stacks.python]` idempotently in `vibe.toml`.
  2. Write `docs/rules/python.md` (`<= 50` lines) recorded in `.vibe/manifest.json`.
  3. Insert a single pointer line inside `AGENTS.md` managed fence markers (`<!-- vibe:start -->` / `<!-- vibe:end -->`).
  4. Scaffold `tach.toml` only when absent (or with `--force`).
  5. Check tool availability (`ruff`, `pyright`, `pytest`, `tach`) and report any missing tools with install instructions without corrupting files.
- **Gate contributions:** Registers `ruff.toml`, `.ruff.toml`, `tach.toml`, and `pyrightconfig.json` with [config-protection](../gates/config-protection.md), and Python suppression patterns (`# noqa`, `# type: ignore`, `# pragma: no cover`, `pytest.mark.skip`, `pytest.mark.xfail`) with [floor-guard](../gates/floor-guard.md).

## Invariants & Failure Modes

- Re-running `vibe add python` MUST be idempotent and preserve user customizations outside managed blocks (and inside existing `tach.toml` unless `--force`).
- During `vibe check`, if any required executable (`ruff`, `tach`, `pyright`, `pytest`) is missing on `PATH` / active `.venv`, the gate MUST exit `2` with an exact install hint.

## Verification Matrix

| Case | Input / Scenario | Expected Exit | Expected Behavior |
| :--- | :--- | :---: | :--- |
| Good | `vibe add python` twice on initialized repo | `0` | Second run is idempotent; preserves custom `tach.toml` |
| Good | `vibe check --stage full` on clean Python repo | `0` | All core gates + `ruff`, `tach`, `pyright`, `pytest` pass |
| Bad | Inject `tach` boundary violation or `ruff` violation | `1` | `vibe check --stage fast` fails with `exit 1` |
| Error | Enabled `python` pack when `tach` or `pyright` binary is missing | `2` | Reports missing prerequisite tool with install hint |

## Acceptance Criteria

- [ ] `vibe add python` passes idempotency, `--dry-run`, missing-tool reporting, and existing-`tach.toml` preservation tests.
- [ ] Self-hosting `vibe check --stage full` exits `0` on this repository in Slice 5, and full isolated temp-repo E2E passes in Slice 6.
