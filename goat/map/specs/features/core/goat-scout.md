# Feature Spec: Goat Scout Brownfield Onboarding Prototype

- **ADR:** [Goat Scout Prototype (v1)](../../../adrs/2026-12-26-goat-scout-prototype.md)
- **Standards:** [testing.md](../../../../craft/testing.md)

## Contract

1. **Skill packaging (`skills/goat-scout/`):**
   - `skills/goat-scout/SKILL.md` MUST use LF line endings, pure ASCII (bytes `<= 127`), stay under `20480` bytes, declare valid frontmatter (`name: goat-scout`, `license: MIT`, `metadata.version` matching `goatmap.core.__version__`), and omit forbidden shell/hook bypass tokens.
   - `skills/goat-scout/` MUST remain zero-dependency (Python `>= 3.11` stdlib and browser-native HTML/CSS/SVG/JS only) and MUST NOT modify `src/goatmap/` or `goat/config.toml`.
2. **Deterministic repository scout (`skills/goat-scout/scout.py`):**
   - MUST run `git ls-files -z --cached --others --exclude-standard` and `git log` with `subprocess.run(..., shell=False)` (falling back to a symlink-safe recursive walk outside git repos) and refuse symlinks/reparse paths.
   - MUST group scanned files into module-level nodes (`module`, `entry`, `config`, `docs`, `infra`) and edges (`imports`, `cycle`, `tested_by`), keeping module graphs compact for interactive display.
   - MUST extract Python imports with `ast`, extract TS/JS/Go/Rust/Java/C# imports with comment-stripped regex, and resolve lightweight aliases/workspaces from `tsconfig.json` (JSONC comment and trailing-comma safe), `package.json`, `go.mod`, and `pyproject.toml`.
   - MUST compute `entryPointCandidates`, `fanIn`/`fanOut`, `bfsOrder`, `interGroupImports`, `intraGroupDensity`, 3-color DFS `cycles`, reverse-BFS `blastRadius`, `gitChurn`, heuristic `tested_by` (explicitly marked heuristic), optional 1-hop diff risk summary, `gitCommitHash` freshness (`fresh`/`dirty`/`unknown`), toolchain command hints, and read-only brownfield pre-flight conflicts (`AGENTS.md`, `README.md`, `.githooks/`, tracked `.md` link/fence issues).
   - MUST default ephemeral outputs (`survey.json` and rendered `.html`) to an OS temporary directory outside the repository root so git status and `goat/camp/` remain untouched.
3. **Tour validation and offline HTML rendering (`scout.py --render` + `viewer.html`):**
   - `validate_tour()` MUST reject empty tours, empty `nodeIds`, non-sequential `order` values, or any node ID absent from `survey.json`, returning exit code `1`.
   - `--render` MUST safely escape `</script>` sequences when embedding JSON inside `<script type="application/json">`, and MUST fall back to a deterministic default tour and init blueprint when `--tour` or `--blueprint` is omitted.
   - `skills/goat-scout/viewer.html` MUST be pure ASCII, LF-only, self-contained with zero external URLs/CDNs, include a `gitCommitHash` freshness badge, a 3-mode depth switch (`Overview`, `Tour`, `Deep Dive`), three side tabs (`Tour`, `Blast Radius`, `Init Blueprint`), clickable component pills, terrain vocabulary (`Solid Ledge`, `Loose Rock`, `Rockslide Zone`, `Trailhead Check`, `Stake the Trail`), explicit heuristic test labeling, an inline SVG animated goat mascot with terrain-reactive moods (`.happy`, `.alert`, `.helmet`), `prefers-reduced-motion` support, and an animation toggle.
   - Strict CLI exit codes: `0` pass, `1` tour validation failure, `2` invalid path, safety error, or malformed JSON input.

## Acceptance Criteria

- Pass (`0`): Running `scout.py <repo>` on a valid repository emits valid `survey.json` with expected module nodes, import edges, cycles, blast radius, pre-flight conflicts, and `gitCommitHash`.
- Pass (`0`): Running `scout.py --render <repo>` emits a standalone HTML file with escaped JSON payload, animated SVG goat markup, depth controls, and zero files created inside `<repo>`.
- Fail (`1`): Passing a `--tour` file containing a hallucinated node ID, empty `nodeIds`, or gapped `order` exits with code `1` and writes no HTML output.
- Error (`2`): Passing a missing target directory or malformed JSON file exits with code `2` with an ASCII `[ERR]` message on stderr.
- Quality gates: `ruff`, `pyright`, `tach`, `pytest`, `baa status`, and `baa check` all exit `0`.
