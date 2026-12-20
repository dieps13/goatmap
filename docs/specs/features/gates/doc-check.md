# SPEC: doc-check Gate

- **Status:** Accepted
- **Release:** [v0.1](../../releases/v0-1.md)

## Scope

### In Scope
- Markdown internal link and `#heading` anchor integrity across repository `.md` files.
- Line and byte budgets for context router files.
- Required section validation for specs and ADRs, plus RFC folder/status invariants.

### Out of Scope
- External HTTP/HTTPS link reachability checks or natural-language grammar checking.
- Capping prose length inside individual RFC proposals (`docs/rfcs/{open,parked,promoted,rejected}/`).

## Contract

Follows shared exit codes and `[FAIL]` output format in [CLI Contract](../core/cli-contract.md). Runs in `--stage fast` and `--stage full`:
- **Links & anchors:** `doc-check` MUST validate every relative Markdown link and `#heading` anchor across tracked/non-ignored `.md` files after stripping fenced code blocks and inline code spans. It MUST skip `http://`, `https://`, and `mailto:` targets.
- **Router budgets:** `doc-check` MUST enforce `router_max_lines` (default `200`) and `router_max_bytes` (default `20000`) on configured `paths.routers` (default `AGENTS.md`, `RULES.md`, `INDEX.md`, `docs/rfcs/README.md`) whenever each file is present.
- **Spec & ADR structure:** Using configured `paths.specs_dir` (default `docs/specs`) and `paths.decisions_dir` (default `docs/decisions`), every non-template file in `<specs_dir>/**/*.md` MUST contain `## Scope` and `## Acceptance Criteria`, and every non-template file in `<decisions_dir>/*.md` MUST contain `## Decision`. Absent optional directories (or `""` entries) MUST be skipped cleanly so non-invasive `vibe init` works without `--with-docs`. Files named `_*` (e.g., `_template.md`, `_feature_template.md`, `_release_template.md`) MUST be skipped from section requirements.
- **RFC lifecycle hygiene:** Using configured `paths.rfcs_dir` (default `docs/rfcs`, skipped when absent or `""`), non-index files under `<rfcs_dir>/` MUST NOT have line/byte caps, MUST NOT contain a `- **Status:**` metadata line (folder is the sole status), and normative docs (`AGENTS.md`, `RULES.md`, `README.md`, `<decisions_dir>/`, `<specs_dir>/`) MUST NOT link into `<rfcs_dir>/open/` or `<rfcs_dir>/parked/`.

## Invariants & Failure Modes

- Symlinked `.md` files MUST be refused per [Runtime Safety](../core/runtime-safety.md).
- Unreadable files or invalid UTF-8 in Markdown docs MUST surface as exit `2`, never silently skipped as `0`.

## Verification Matrix

| Case | Input / Scenario | Expected Exit | Expected Behavior |
| :--- | :--- | :---: | :--- |
| Good | Valid docs repo with external URLs and links inside code fences | `0` | Passes; ignores code blocks and external URLs |
| Bad | Broken relative link or missing `#heading` anchor | `1` | Emits `[FAIL] doc-check <file>:<line>` per broken target |
| Bad | Router >200 lines, spec missing `## Scope`, RFC with `Status:`, or ADR linking `rfcs/open/` | `1` | Emits `[FAIL] doc-check` with offending rule and fix |
| Error | Corrupt UTF-16 / invalid UTF-8 `.md` file | `2` | Emits `[ERR] doc-check` and exits `2` |

## Acceptance Criteria

- [ ] `doc-check` passes (`0`) on this repository itself (self-hosting) and catches all listed violations (`1`) in fixture tests.
- [ ] All code-fence/inline-code exemptions and encoding/symlink failure modes (`2`) have automated regression tests.
