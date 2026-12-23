# SPEC: CLI Contract & User Commands

- **Status:** Accepted
- **Release:** [v0.1](../../releases/v0-1.md), [v0.2](../../releases/v0-2.md), [v0.3](../../releases/v0-3.md), [v0.4](../../releases/v0-4.md), [v0.5](../../releases/v0-5.md)

## Scope

### In Scope
- Top-level command surface (5 verbs): `vibe init`, `vibe check`, `vibe doctor`, `vibe map`, `vibe memory`.
- Global flags: `-C <dir>`, `--json`, `--non-interactive`, `--debug`, `--version`.
- Strict exit-code semantics (`0`/`1`/`2`) and deterministic text / JSON output formats.

### Out of Scope
- Additional top-level commands (such as `vibe debt`) deferred to future releases.
- Interactive TUI prompts or shell-completion installers.

## Contract

- **Global flags:**
  - `-C <dir>` MUST resolve the target repository root without requiring `cd &&`.
  - `--json` MUST emit exactly one JSON object (`ensure_ascii=True`) with zero ANSI sequences or prompts.
  - `--non-interactive` MUST guarantee zero stdin prompts even under agent-allocated PTYs.
  - `--debug` MUST print Python tracebacks only when explicitly set; default errors MUST print one problem, one fix, and a `--help` pointer.
- **Exit codes:**
  - `0`: pass / command succeeded.
  - `1`: blocking gate violation, drift, or missing setup (`vibe doctor` without `vibe.toml`).
  - `2`: invalid CLI usage, malformed/unreadable config, missing prerequisite executable, or git/runtime error. Commands MUST NEVER mask `2` as `0`.
- **Commands:**
  - `vibe init [--dry-run] [--force] [--with-docs] [--install-hooks] [--with-commit-hook] [--local]`: By default, MUST scaffold only Vibe's non-invasive footprint: `AGENTS.md` (managed block `<!-- vibe:start -->` / `<!-- vibe:end -->` with embedded Harness Flow), `vibe.toml` (user-owned config, excluded from `.vibe/manifest.json` and protected by `config-protection`), `.vibe/.gitignore` (ignoring `logs/`, `tmp/`, `work/`), `.vibe/manifest.json` (SHA-256 ledger for Vibe-managed files), and `.githooks/pre-commit`. When `--with-docs` is passed, MUST additionally scaffold `RULES.md`, `docs/rules/swarm.md`, `docs/decisions/_template.md`, `docs/specs/` (`_feature_template.md`, `_release_template.md`, `releases/`, `features/`), and `docs/rfcs/` (`README.md`, `_template.md`, `open/`, `promoted/`, `rejected/`). When `--with-commit-hook` is passed, MUST additionally scaffold `.githooks/commit-msg` invoking `vibe check --gate commit-check --commit-msg-file`. When `--local` is passed, MUST attach strictly inside `.vibe/` (`.vibe/vibe.toml`, `.vibe/.gitignore`, `.vibe/manifest.json`) and register `.vibe/` in worktree-safe `info/exclude` without touching tracked files, and MUST reject `--with-docs`, `--install-hooks`, or `--with-commit-hook` (see [Local Attach](local-attach.md)). It MUST NOT overwrite unmanaged or user-modified files unless `--force` is set, MUST refuse damaged/orphan fence markers, and MUST NOT silently overwrite an existing `core.hooksPath`, `hooks/pre-commit`, or (when `--with-commit-hook` is set or `.githooks/commit-msg` exists) `hooks/commit-msg` when `--install-hooks` is passed without `--force`.
  - `vibe check [--stage fast|full] [--gate <id>] [--base <ref>] [--allow-config-change] [--record <work-dir>] [--expect-fail] [--commit-msg-file <path>] [--parallel] [--reuse-verdict]`:
    - `--stage fast` (target `< 10s`, pre-commit / inner loop): `doc-check`, `safety-scan`, `floor-guard`, `config-protection`, plus configured `[commands].fast` from [External Commands](../gates/external-commands.md).
    - `--stage full` (default for manual/CI runs): all `fast` gates plus `custom-checks` and configured `[commands].full`.
    - Optional core gates (enabled via `gates.enabled` or `--gate <id>`): `commit-check` (`fast`, requires `--commit-msg-file <path>` when targeted via `--gate`; skips cleanly during stage runs without it; see [commit-check](../gates/commit-check.md)), `shortcut-debt` (`fast`, see [shortcut-debt](../gates/shortcut-debt.md)), `spec-freshness` (`full`, see [spec-freshness](../gates/spec-freshness.md)), `worktree-guard` (`fast`, see [worktree-guard](worktree-guard.md)), `ci-security` (`full`, skips cleanly when `.github/workflows/` is absent or has no workflow files; see [ci-security](../gates/ci-security.md)), and `skill-lint` (`full`, skips cleanly when no skill packs exist; see [skill-lint](../gates/skill-lint.md)).
    - `--parallel`: signals parallel execution for `worktree-guard`; rejected with exit `2` if targeted at another `--gate` or stage run without `worktree-guard` enabled.
    - `--reuse-verdict`: looks up and stores passing stage verdicts under `.vibe/tmp/verdicts/` keyed by `git patch-id --stable`, `stage`, `base_ref`, `vibe_version`, and config digest (see [Patch-ID Verdict Reuse](patch-id-verdict-reuse.md)). Mutually exclusive with `--record`, `--expect-fail`, `--gate`, `--allow-config-change`, `--parallel`, and `--commit-msg-file` (exit `2`).
    - `--record <work-dir>` (optional, plus `--expect-fail` for red reproduction proofs): writes sanitized verification logs and SHA-256-verified JSON evidence under `<work-dir>/evidence/` (see [Verified Evidence](verified-evidence.md)). `--expect-fail` without `--record` MUST exit `2`.
  - `vibe doctor [--work] [--mermaid] [--worktree] [--parallel] [--review-base <ref>] [--converge <spec>] [--plan <plan.md>] [--base <ref>] [--append-to <path>]`: MUST validate `vibe.toml` (falling back to `.vibe/vibe.toml` and reporting the active config path; missing both exits `1` with `fix: vibe init`; malformed/unreadable file or legacy `[stacks]` exits `2`), detect SHA-256 drift for Vibe-managed files in `.vibe/manifest.json` (excluding user-owned `vibe.toml`), check `git config core.hooksPath`, check `line-endings` (fail `exit 1` on CRLF in `.githooks/pre-commit` or `.githooks/commit-msg`; emit non-blocking `skip` `autocrlf-lf-advisory` when `core.autocrlf=true` lacks LF pinning in `.gitattributes`), and verify executables configured under `[commands]`. Mode flags `--work`, `--worktree`, and `--converge` are mutually exclusive (exit `2`). When `--work` is passed, MUST instead discover and validate two-track `.vibe/work/build/<release>/<work-id>/` (`plan.md` without `- **Status:**`, optional `Depends-On`/`Owns` DAG headers, `runs/*.md`, and mandatory `- **Evidence:**` records on passing runs), `.vibe/work/debug/<YYYY-MM-DD-slug>/` (`findings.tsv` triage validation and evidence linkage per [Work Tracks & Triage](work-tracks-and-triage.md)), and legacy `.vibe/work/<release>/<work-id>/` (such as `v0-1/*`), deriving `PENDING`, `BLOCKED`, `READY`, `IN_PROGRESS`, `STALE`, or `DONE` from `runs/*.md` headers, `findings.tsv`, DAG dependencies, `git cat-file -e`, and `content_sha256` (see [Plan DAG Coordination](plan-dag-coordination.md)). When `--mermaid` is passed with `--work` (mutually exclusive with `--json`), MUST emit a deterministic ASCII `flowchart LR` graph while preserving `0`/`1`/`2` exit codes. When `--worktree` is passed (optional `--parallel` and `--review-base <ref>`; invalid without `--worktree` exits `2`), MUST inspect `worktree-state`, `worktree-guard`, `worktrees` classification (`main`, `harness-owned`, `wip`, `scratch`), and optional `BASE..HEAD` `review-package`. When `--converge <spec>` is passed (optional `--plan <plan.md>`, `--base <ref>`, `--append-to <path>`; `--base` requires `--plan`, and all three require `--converge`, else exit `2`), MUST audit real files/symbols against spec markers, plan `Owns`, and diff (ignoring `- [x]` checkboxes), exit `0` without mutating `--append-to` when converged, and exit `1` with `missing`/`partial`/`contradicts`/`unrequested` gaps (appending strictly under `.vibe/work/` when `--append-to` is set). Each failure MUST fit one line: `[FAIL] <check>: <reason> | fix: <cmd>`.
  - `vibe map [--budget <bytes>] [--no-fence]`: Read-only deterministic symbol mapper across supported source extensions using pure stdlib regex tables, shared-folder prioritization, adaptive symbol caps (`3`/file for `<= 8` files, `1`/file for `> 8` files), strict UTF-8 byte budget (default `2048`, range `[256, 65536]`), and content-hash nonce fences (omitted with `--no-fence` or `--json`; see [Codebase Map](codebase-map.md)).
  - `vibe memory {add,recall,supersede,history,doctor}`: Scoped immutable Markdown memory vault under `.vibe/memory/project/` (gitignored) and `.vibe/memory/team/` (tracked) (see [Memory Vault](memory-vault.md)). Subcommands: `add --scope project|team (--body <text> | --file <path>) [--tag <tag>]`, `recall <query> [--scope project|team] [--max-tokens <n>] [--no-fence]`, `supersede <old-id> (--body <text> | --file <path>) [--tag <tag>]`, `history <entry-id>`, and `doctor`. Recall wraps text output in content-hash nonce fences (omitted with `--no-fence` or `--json`, where fake fence markers are sanitized and truncation emits `memory-truncated`). Write acknowledgements never echo raw bodies; secrets/hidden Unicode and unignored `project` writes fail closed (`exit 1`); symlinks/hardlinks/traversal or missing subcommands exit `2`.
- **Default text output:**
  ```text
  [FAIL] floor-guard src/app/foo.py:42 | new-suppression (# noqa) | fix: remove suppression and fix root cause
  [PASS] doc-check (0 issues, 0.04s)
  SUMMARY: FAIL (4 passed, 1 failed, 0 errors)
  ```
- **JSON schema (`--json`):** `{schema_version, status, exit_code, stage, gates: [{id, status, duration_ms, findings: [{path, line, rule, message, fix}]}]}`.

## Invariants & Failure Modes

- `--dry-run` on `init` MUST NOT mutate disk or `.vibe/manifest.json`.
- Unknown flags, unknown `--gate <id>`, or non-existent `-C <dir>` MUST fail closed with exit `2`.
- Interrupted or conflicting writes are governed by [Runtime Safety](runtime-safety.md).

## Verification Matrix

| Case | Input / Scenario | Expected Exit | Expected Behavior |
| :--- | :--- | :---: | :--- |
| Good | `vibe doctor -C <repo> --json` on valid repo | `0` | Valid single-object ASCII JSON with `status="pass"` |
| Good | Re-run `vibe init` after editing outside managed fence | `0` | Updates managed block only; preserves user edits |
| Bad | `vibe doctor` when `vibe.toml` is missing | `1` | Emits `[FAIL] ... | fix: vibe init` |
| Bad | `vibe check --stage fast` on violating repo | `1` | Prints `[FAIL]` findings + `SUMMARY: FAIL` |
| Error | Malformed `vibe.toml`, orphan fence, or `-C` missing | `2` | Fails closed with actionable fix; no traceback without `--debug` |

## Acceptance Criteria

- [ ] `vibe --version`, `-C`, `--json`, `--non-interactive`, and `--debug` behave per contract across Windows PowerShell 5.1 and POSIX.
- [ ] `vibe init` and `vibe doctor` tests verify pass (`0`), missing-config/violation (`1`), and malformed/orphan-fence errors (`2`).
