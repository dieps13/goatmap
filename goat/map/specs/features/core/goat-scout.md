# Feature Spec: Headless Goat Scout Briefing and Impact Radar

- **ADRs:** [Goat Scout Prototype (v1)](../../../adrs/2026-12-26-goat-scout-prototype.md), [Headless Goat Scout (Direction 2)](../../../adrs/2026-12-28-headless-goat-scout.md), [Plugin-First Distribution and Opt-In Hooks](../../../adrs/2026-12-29-plugin-first-distribution-and-opt-in-hooks.md)
- **Standards:** [testing.md](../../../../craft/testing.md)

## Contract

1. **Skill packaging (`skills/goat-scout/`):**
   - `skills/goat-scout/` MUST contain exactly two zero-dependency files: `SKILL.md` and `scripts/scout.py` (no `viewer.html` or browser/frontend runtime).
   - `skills/goat-scout/SKILL.md` MUST use LF line endings, pure ASCII (bytes `<= 127`), stay under `20480` bytes, declare valid frontmatter (`name: goat-scout`, `license: MIT`, `metadata.version` matching `goatmap.core.__version__`), and omit forbidden shell/hook bypass tokens.
   - `skills/goat-scout/` MUST remain zero-dependency (Python `>= 3.11` stdlib only) and MUST NOT modify `src/goatmap/` or `goat/config.toml`.
2. **Deterministic repository scout (`skills/goat-scout/scripts/scout.py`):**
   - MUST run `git ls-files -z --cached --others --exclude-standard` and `git log` with `subprocess.run(..., shell=False)` (falling back to a symlink-safe recursive walk outside git repos) and refuse symlinks/reparse paths.
   - MUST group scanned files into module-level nodes (`module`, `entry`, `config`, `docs`, `infra`) and edges (`imports`, `cycle`, `tested_by`), keeping `survey.json` at `schemaVersion: 1`.
   - MUST extract Python imports with `ast`, extract TS/JS/Go/Rust/Java/C# imports with comment-stripped regex, and resolve lightweight aliases/workspaces from `tsconfig.json` (JSONC comment and trailing-comma safe), `package.json`, `go.mod`, and `pyproject.toml`.
   - MUST compute `entryPointCandidates`, `fanIn`/`fanOut`, `bfsOrder`, `interGroupImports`, `intraGroupDensity`, 3-color DFS `cycles`, reverse-BFS `blastRadius`, `gitChurn`, heuristic `tested_by` (explicitly marked heuristic), optional 1-hop `diffRisk` summary, `gitCommitHash` freshness (`fresh`/`dirty`/`unknown`), toolchain command hints, and read-only brownfield pre-flight conflicts (`AGENTS.md`, `README.md`, `.githooks/`, tracked `.md` link/fence issues).
   - MUST default ephemeral outputs (`survey.json` and `brief.md`) to an OS temporary directory outside the repository root using UTF-8 and LF line endings (`newline="\n"`) so git status and `goat/camp/` remain untouched.
3. **Headless Markdown briefing and terminal refactoring queries (`scout.py`):**
   - Default scan (`scout.py <repo>`) MUST emit `survey.json` (`-o`/`--output`) and companion `brief.md` (`--brief`, default sibling of `survey.json`), keeping `brief.md` pure ASCII, LF, and `<= 120` lines, and MUST print `brief.md` when `--stdout` is passed.
   - `brief.md` MUST summarize layers/entrypoints, top hotspots (`cycles`, `high-fan-in`, `high-churn`, missing heuristic test links), 1-hop `diffRisk`, upfront pre-flight conflicts (`path:line`), and a draft `baa init` + `goat/config.toml` + `packs/` + `ADR-000` blueprint, preserving explicit `heuristic` labels for `tested_by`.
   - `--impact <module-or-file>` MUST accept node ID, module name, or POSIX/Windows file path (reusing `--survey <survey.json>` when supplied), print metrics, risks, direct (`+1`) and transitive (`+2`) dependents, outgoing imports, and heuristic `tested_by` links, and exit `1` (`[FAIL]`) on unknown or ambiguous targets.
   - `--diff` MUST print a concise 1-hop working-tree `diffRisk` report (freshness, changed/affected modules, affected layers, risk flags, and heuristic test targets), supporting `--survey <survey.json>`.
   - Strict CLI exit codes: `0` pass, `1` unknown or ambiguous `--impact` target, `2` invalid path, safety error, or malformed JSON input.

## Acceptance Criteria

- Pass (`0`): Running `scout.py <repo> --stdout` emits valid `survey.json` (`schemaVersion: 1`) and `brief.md` (`<= 120` lines, ASCII, LF) outside `<repo>`, leaving `<repo>` untouched.
- Pass (`0`): Running `scout.py <repo> --impact <target>` (by node ID, module name, or POSIX/Windows file path) prints direct (`+1`), transitive (`+2`), and `heuristic` test targets.
- Pass (`0`): Running `scout.py <repo> --diff` prints 1-hop working-tree risk flags and heuristic test targets.
- Fail (`1`): Running `--impact <unknown>` exits with code `1` and emits `[FAIL]` on stderr.
- Error (`2`): Passing a missing target directory or malformed JSON file exits with code `2` with an ASCII `[ERR]` message on stderr.
- Quality gates: `viewer.html` is absent; `ruff`, `pyright`, `tach`, `pytest`, `baa status`, and `baa check` all exit `0`.
