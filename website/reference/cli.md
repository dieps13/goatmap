# CLI Reference

GoatMap (`0.3.1`) exposes exactly **3 commands**: `init`, `status`, and `check`.

## Global Flags

Accepted before or after the command name:

| Flag | Description |
| :--- | :--- |
| `-C`, `--directory <dir>` | Run as if started inside `<dir>` |
| `--json` | Emit a single-object ASCII JSON report (`ensure_ascii=True`) |
| `--debug` | Print Python tracebacks on errors |
| `--version` | Print the CLI version (`0.3.1`) and exit |

## Exit Codes

| Exit Code | Meaning | Typical Examples |
| :---: | :--- | :--- |
| `0` | Pass | All checks passed, clean `gmap status`, dry-run preview completed |
| `1` | Blocking violation | Broken link, DAG cycle, `dag-lit-archive-link`, missing required section, budget overflow, secret, foreign `goat/camp/` file, protected file edit, command exit `1` |
| `2` | Tool, config, safety, or usage error | Missing or malformed `goat/config.toml`, invalid profile/mode/reviewer value, missing binary, timeout, symlink refusal, invalid flag |

Error states never silently downgrade from `2` to `0`.

## `gmap init`

Scaffold `README.md`, managed `AGENTS.md` fence, profile-specific `goat/` Context OS, composed `LAWS.md`/`TRAIL.md`, `goat/config.toml`, and `.githooks/pre-commit`.

```text
gmap init [--profile {prod,lab}] [--mode {cruise,guided,strict}] [--reviewer {human,agent,both}] [--local] [--dry-run] [--force]
```

- `--profile {prod,lab}`: Choose `prod` (default, software delivery) or `lab` (research/R&D with `map/briefs/`, `literature/{surveys,findings,sources.bib,archive/}`, `tracks/{survey,lab,deliver}/`).
- `--mode {cruise,guided,strict}`: Choose `cruise` (zero mid-flight gates, safety floor intact, human-approved commits), `guided` (default, 2-Gate Batch Autonomy), or `strict` (expanded protected files and explicit verification evidence).
- `--reviewer {human,agent,both}`: Choose `human`, `agent`, or `both` (defaults to `both` for `guided`/`strict`, `agent` for `cruise`).
- `--local`: Scaffold inside `goat/` only, append `goat/` to `.git/info/exclude`, and leave `README.md`, `AGENTS.md`, and git hooks untouched.
- `--dry-run`: Preview every planned action without writing files or modifying git config.
- `--force`: Overwrite existing files and update conflicting `git config core.hooksPath` or `hooks/pre-commit`.

## `gmap status`

Read-only snapshot showing active `profile`, `mode`, and `reviewer`, repo health, derived `goat/tracks/` states, git summary, and optional codebase symbol map. Never prunes `goat/camp/`.

```text
gmap status [--all] [--map]
```

- Default: Runs read-only health probes (`config`, `core-docs`, `hooks`, `camp-guard`, `tracks`), displays active `profile`/`mode`/`reviewer`, reports current branch, dirty file count, and up to 3 recent commits, and lists active (non-`DONE`) work items.
- `--all`: Include `DONE` items when listing `goat/tracks/`.
- `--map`: Append a compact, deterministic codebase symbol map wrapped in content-hash nonce fences (`<<<GOAT_MAP:<nonce>>>>` ... `<<<END_GOAT_MAP:<nonce>>>>`, default `2048`-byte UTF-8 budget).

## `gmap check`

Run the 5 core checks and configured `[commands]` from `goat/config.toml`.

```text
gmap check [--fast] [--only <id>] [--allow-protected]
```

- Default (full): Runs all 5 core checks (`markdown-dag`, `camp-guard`, `safety`, `protected-files`, `gear-checks`) plus `[commands].fast` and `[commands].full`.
- `--fast`: Fast pre-commit mode used by `.githooks/pre-commit`. Runs `markdown-dag`, `camp-guard`, `safety`, `protected-files`, and `[commands].fast` (skips `gear-checks` and `[commands].full`).
- `--only <id>`: Run a single core check ID or configured `[commands]` ID.
- `--allow-protected`: Allow changes to files matching `[protected].files`.

## Environment Override

| Variable | Effect |
| :--- | :--- |
| `GOAT_ALLOW_PROTECTED=1` | Equivalent to passing `--allow-protected` to `gmap check` (also honored by `.githooks/pre-commit`). Require explicit human approval before setting. |

## Output Formats

Default text output uses ASCII tags (`[PASS]`, `[FAIL]`, `[ERR]`, `[SKIP]`):

```text
[FAIL] markdown-dag goat/map/briefs/methodology.md:12 | dag-lit-archive-link (Relative link into literature/archive/ forbidden) | fix: Cite the paper by backtick citekey matching literature/sources.bib
[PASS] camp-guard (0 issues, 0.01s)
SUMMARY: FAIL (1 passed, 1 failed, 0 errors)
```

With `--json`, `gmap init` and `gmap check` emit a single ASCII JSON object (`schema_version: 2`):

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

With `--json`, `gmap status` emits `schema_version: 2`, `stage: "status"`, `profile`, `mode`, `reviewer`, `health`, `tracks`, `repo`, and optional `map` (when `--map` is passed).

## See Also

- [Config & Checks](./gates.md)
- [Languages & Custom Checks](../recipes/index.md)
