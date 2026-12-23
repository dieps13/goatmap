# SPEC: skill-lint Gate, Language Adapter Recipes, and Starter SKILL.md Pack

- **Status:** Accepted
- **Release:** [v0.5](../../releases/v0-5.md)

## Scope

### In Scope
- Optional `full`-stage core gate `skill-lint` in `src/vibe/gates/skill_lint.py` using Python stdlib only.
- Copy-paste per-language `[commands]` / LSP / MCP / `floor_patterns` recipes in `docs/recipes/languages/{README,python,typescript,go,rust}.md`, including fail-closed JSON wrapper guidance for exit-0-on-findings scanners (`semgrep`, `axe`).
- Minimal starter skill pack `skills/vibe-harness/{SKILL.md,references/commands.md}` passing `skill-lint`.
- Registration in `OPTIONAL_CORE_GATES` and `vibe.gates.__init__` (Slice 3).

### Out of Scope
- Runtime language plugins (`vibe.plugins`), lockfile auto-detection in `vibe init`, or auto-installing LSP/MCP servers.
- Bundling third-party YAML parsers or downloading external skills.

## Contract

Follows shared exit codes in [CLI Contract](../core/cli-contract.md) and safety invariants in [Runtime Safety](../core/runtime-safety.md):
- **Discovery & skipping:** Scan `skills/*/` and `.agents/skills/*/` for skill directories containing `SKILL.md` (sorted deterministically). When neither root exists or contains any skill directories, return `skip` (non-blocking `exit 0`).
- **Safety checks (`exit 2`):** Enforce `ensure_within_root`, refuse symlinks, junctions, hardlinks, non-regular files, and invalid UTF-8 / UTF-16 / UTF-32 BOMs (`SafetyError` -> gate status `"error"`, `exit 2`).
- **Skill lint rules (`exit 1`):**
  - `skill-frontmatter-invalid`: Require opening/closing `---` YAML frontmatter block with strict key/value parsing (no duplicate keys, no tabs/arbitrary YAML objects). Enforce the `agentskills.io` 6-key allowlist: `name`, `description`, `license`, `compatibility`, `metadata`, `allowed-tools`. Require non-empty `name` matching the parent directory slug (`^[a-z0-9][a-z0-9-]*$`) and non-empty `description`.
  - `skill-size-exceeded`: Total `SKILL.md` UTF-8 size MUST be strictly `< 20480` bytes (20 KB compaction-cut cap).
  - `skill-ref-escape`: Markdown links inside `SKILL.md` or `references/*.md` MUST NOT escape the skill root via `..` (e.g. `../other-skill/`) or absolute paths.
  - `skill-ref-unreachable`: Every non-hidden `.md` file under `references/` MUST be linked directly from `SKILL.md` (one-hop reachability), and every relative `references/...` link inside `SKILL.md` MUST resolve to an existing regular file.
  - `skill-dev-test-file`: Reject dev test fixtures inside a skill pack (`test-*.md`, `*_test.md`, or `tests/` files).
  - `skill-host-env`: Reject host-specific environment variables (e.g. `${CLAUDE_PROJECT_DIR}`, `$CLAUDE_PROJECT_DIR`, `${CLAUDE_PLUGIN_ROOT}`, `${CODEX_HOME}`, `${GEMINI_CLI_HOME}`).
  - `skill-unsafe-command`: Reject pipe-to-shell, prompt-injection bypass flags, or hidden/bidirectional Unicode (`curl ... | sh`, `wget ... | sh`, `irm ... | iex`, `iwr ... | iex`, `--dangerously-skip-permissions`, `--dangerously-*`, `--no-verify`, hidden/bidi Unicode controls) across `SKILL.md` and `references/*.md`.
  - `skill-mirror-parity`: When the same skill name exists under both `skills/<name>/` and `.agents/skills/<name>/`, verify identical SHA-256 content (and identical canary marker line if `<!-- canary: <id> -->` is present) across both `SKILL.md` files and matching `references/` file sets.
- **Language adapter recipes (`docs/recipes/languages/`):**
  - Provide concise, copy-paste `vibe.toml` `[commands]`, `floor_patterns`, LSP/MCP notes, and fail-closed JSON wrapper examples (converting exit-0-on-findings scanners such as `semgrep` or `axe` into non-zero exit `1` on findings) for Python, TypeScript, Go, and Rust.
- **Starter pack (`skills/vibe-harness/`):**
  - Provide `skills/vibe-harness/SKILL.md` (valid 6-key frontmatter, `< 20 KB`, linking `references/commands.md`) and `skills/vibe-harness/references/commands.md`.

## Invariants & Failure Modes

- Pure stdlib only; zero runtime plugins; zero network access; zero `shell=True`.
- Raw matched unsafe strings or secret-like tokens are never echoed verbatim in findings (report rule ID, path, line, and fix).
- Output ordering is deterministic by `(path, line, rule)`.

## Verification Matrix

| Case | Input / Scenario | Expected Exit | Expected Behavior |
| :--- | :--- | :---: | :--- |
| Good | No `skills/` or `.agents/skills/` directory | `0` | Returns `skip` cleanly |
| Good | Valid pack with allowlisted frontmatter, `< 20 KB`, one-hop `references/` link, and mirrored copy with matching SHA-256 | `0` | Passes with zero findings |
| Bad | Extra frontmatter key, `>= 20480` bytes, `../other-skill/` link, orphan `references/extra.md`, `test-demo.md`, `${CLAUDE_PROJECT_DIR}`, `curl ... \| sh`, `--dangerously-skip-permissions`, `--no-verify`, hidden Unicode, or drifted mirror copy | `1` | Emits exact matching rule IDs with actionable fix hints |
| Error | Symlink, hardlink, or invalid UTF-8 inside a skill directory | `2` | Fails closed with `error` |

## Acceptance Criteria

- [ ] `src/vibe/gates/skill_lint.py` implements `run_skill_lint` enforcing all 8 skill lint rules with pure stdlib and symlink/hardlink/UTF-8 safety.
- [ ] `docs/recipes/languages/{README,python,typescript,go,rust}.md` cover `[commands]`, `floor_patterns`, LSP/MCP guidance, and fail-closed exit-0 wrapper recipes.
- [ ] `skills/vibe-harness/{SKILL.md,references/commands.md}` passes `run_skill_lint` cleanly.
- [ ] Unit tests in `tests/unit/test_skill_lint.py` cover `good`, `bad`, and `error` fixtures for all 8 rules plus the repo's own `skills/vibe-harness/`.
