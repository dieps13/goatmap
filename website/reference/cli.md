# CLI Reference

Vibe (`0.3.0`) exposes exactly **3 commands**: `init`, `status`, and `check`.

## Global Flags

Accepted before or after the command name:

| Flag | Description |
| :--- | :--- |
| `-C`, `--directory <dir>` | Run as if started inside `<dir>` |
| `--json` | Emit a single-object ASCII JSON report (`ensure_ascii=True`) |
| `--debug` | Print Python tracebacks on errors |
| `--version` | Print the CLI version (`0.3.0`) and exit |

## Exit Codes

| Exit Code | Meaning | Typical Examples |
| :---: | :--- | :--- |
| `0` | Pass | All checks passed, clean `vibe status`, dry-run preview completed |
| `1` | Blocking violation | Broken link, DAG cycle, `dag-refs-pdf-link`, missing required section, budget overflow, secret, foreign `vibe/tmp/` file, protected file edit, command exit `1` |
| `2` | Tool, config, safety, or usage error | Missing or malformed `vibe/config.toml`, invalid profile/mode/reviewer value, missing binary, timeout, symlink refusal, invalid flag |

Error states never silently downgrade from `2` to `0`.

## `vibe init`

Scaffold `README.md`, managed `AGENTS.md` fence, profile-specific `vibe/` Context OS, composed `RULES.md`/`PROCESS.md`, `vibe/config.toml`, and `.githooks/pre-commit`.

```text
vibe init [--profile {prod,lab}] [--mode {cruise,guided,strict}] [--reviewer {human,agent,both}] [--local] [--dry-run] [--force]
```

- `--profile {prod,lab}`: Choose `prod` (default, software delivery) or `lab` (research/R&D with `protocol/`, `lit/{surveys,papers}/`, `refs/{sources.bib,pdfs/}`, `works/{survey,lab,deliver}/`).
- `--mode {cruise,guided,strict}`: Choose `cruise` (zero mid-flight gates, safety floor intact, human-approved commits), `guided` (default, 2-Gate Batch Autonomy), or `strict` (expanded protected files and explicit verification evidence).
- `--reviewer {human,agent,both}`: Choose `human`, `agent`, or `both` (defaults to `both` for `guided`/`strict`, `agent` for `cruise`).
- `--local`: Scaffold inside `vibe/` only, append `vibe/` to `.git/info/exclude`, and leave `README.md`, `AGENTS.md`, and git hooks untouched.
- `--dry-run`: Preview every planned action without writing files or modifying git config.
- `--force`: Overwrite existing files and update conflicting `git config core.hooksPath` or `hooks/pre-commit`.

## `vibe status`

Read-only snapshot showing active `profile`, `mode`, and `reviewer`, repo health, derived `vibe/works/` states, git summary, and optional codebase symbol map. Never prunes `vibe/tmp/`.

```text
vibe status [--all] [--map]
```

- Default: Runs read-only health probes (`config`, `core-docs`, `hooks`, `tmp-guard`, `works`), displays active `profile`/`mode`/`reviewer`, reports current branch, dirty file count, and up to 3 recent commits, and lists active (non-`DONE`) work items.
- `--all`: Include `DONE` items when listing `vibe/works/`.
- `--map`: Append a compact, deterministic codebase symbol map wrapped in content-hash nonce fences (`<<<VIBE_MAP:<nonce>>>>` ... `<<<END_VIBE_MAP:<nonce>>>>`, default `2048`-byte UTF-8 budget).

## `vibe check`

Run the 5 core checks and configured `[commands]` from `vibe/config.toml`.

```text
vibe check [--fast] [--only <id>] [--allow-protected]
```

- Default (full): Runs all 5 core checks (`markdown-dag`, `tmp-guard`, `safety`, `protected-files`, `tools-checks`) plus `[commands].fast` and `[commands].full`.
- `--fast`: Fast pre-commit mode used by `.githooks/pre-commit`. Runs `markdown-dag`, `tmp-guard`, `safety`, `protected-files`, and `[commands].fast` (skips `tools-checks` and `[commands].full`).
- `--only <id>`: Run a single core check ID or configured `[commands]` ID.
- `--allow-protected`: Allow changes to files matching `[protected].files`.

## Environment Override

| Variable | Effect |
| :--- | :--- |
| `VIBE_ALLOW_PROTECTED=1` | Equivalent to passing `--allow-protected` to `vibe check` (also honored by `.githooks/pre-commit`). Require explicit human approval before setting. |

## Output Formats

Default text output uses ASCII tags (`[PASS]`, `[FAIL]`, `[ERR]`, `[SKIP]`):

```text
[FAIL] markdown-dag vibe/docs/protocol/methodology.md:12 | dag-refs-pdf-link (Relative link into vibe/refs/pdfs/ forbidden) | fix: Cite the paper by backtick citekey matching vibe/refs/sources.bib
[PASS] tmp-guard (0 issues, 0.01s)
SUMMARY: FAIL (1 passed, 1 failed, 0 errors)
```

With `--json`, `vibe init` and `vibe check` emit a single ASCII JSON object (`schema_version: 2`):

```json
{
  "schema_version": 2,
  "status": "pass",
  "exit_code": 0,
  "stage": "fast",
  "checks": [
    {
      "id": "markdown-dag",
      "status": "pass",
      "duration_ms": 18,
      "findings": []
    }
  ]
}
```

With `--json`, `vibe status` emits `schema_version: 2`, `stage: "status"`, `profile`, `mode`, `reviewer`, `health`, `works`, `repo`, and optional `map` (when `--map` is passed).

## See Also

- [Config & Checks](./gates.md)
- [Languages & Custom Checks](../recipes/index.md)
