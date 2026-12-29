<p align="center">
  <img src="https://raw.githubusercontent.com/dieps13/goatmap/main/.github/assets/mascot.png" alt="Goatmap Mascot" width="210" />
</p>

<h1 align="center">Goatmap</h1>

<p align="center">
  <strong>Not a roadmap. A mountain goat trail for AI coding and research agents.</strong><br />
  <em>Steep codebases. Loose rocks. Run <code>baa</code> and follow the goat.</em>
</p>

<p align="center">
  <a href="https://github.com/dieps13/goatmap/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/dieps13/goatmap/ci.yml?branch=main&amp;style=flat-square&amp;label=ci&amp;labelColor=071e26&amp;color=129692" alt="CI status" /></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-0b5f66?style=flat-square&amp;labelColor=071e26" alt="Python 3.11+" />
  <img src="https://img.shields.io/badge/dependencies-0%20stdlib%20only-129692?style=flat-square&amp;labelColor=071e26" alt="Zero runtime dependencies" />
  <img src="https://img.shields.io/badge/works%20with-5%2B%20agents-0b5f66?style=flat-square&amp;labelColor=071e26" alt="Works with 5+ agents" />
  <a href="https://github.com/dieps13/goatmap/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-MIT-0b5f66?style=flat-square&amp;labelColor=071e26" alt="MIT license" /></a>
</p>

<p align="center">
  <strong>3 commands &middot; 0 dependencies &middot; 7 core gates &middot; 20 playbooks &amp; 9 checks</strong><br />
  <sub>Python 3.11+ stdlib only &middot; Windows, macOS, and Linux &middot; Strict exit codes 0, 1, 2</sub>
</p>

<p align="center">
  <a href="#the-mountain-goat-story">The Story</a> &middot;
  <a href="#the-cliff-vs-the-trail">Before / After</a> &middot;
  <a href="#30-second-climb">Quickstart</a> &middot;
  <a href="#anatomy-of-a-goat-trail">Trail Anatomy</a> &middot;
  <a href="#pick-your-terrain">Profiles &amp; Modes</a> &middot;
  <a href="#the-craft-and-gear-packs">Packs</a> &middot;
  <a href="#bring-the-goat-into-your-agent">Agent Skill</a> &middot;
  <a href="#cli-reference">CLI</a> &middot;
  <a href="#faq">FAQ</a>
</p>

---

## The Mountain Goat Story

A mountain goat crosses an 80-degree cliff face on ledges the size of a coin, and leaves a clear trail the rest of the herd can follow without slipping.

Left unsupervised, AI coding and research agents do the opposite. They bloat `AGENTS.md` into a 900-line junk drawer, implement half-baked brainstorms, link docs in endless circles, write `Status: DONE` by hand and forget to update it, leak local paths or secrets, and dump raw PDFs right next to half-finished notes.

**Goatmap** puts the mountain goat inside your repository. Everything lives in one self-contained `goat/` directory guarded by a deterministic 3-command CLI (`baa init`, `baa status`, `baa check`). Every cliff edge is marked. Every core file stays budgeted. Every green check is earned, not guessed.

## Design Philosophy: Leave a Trail

> "AI writes code fast, forgets rules early, and lets projects rot quietly. Goatmap makes the agent leave a clear trail behind it."

- *"Built for people who want control over their software, not vibe-coding for speed alone."*
- *"One plain-text `goat/` folder in Git -- 90% of daily work runs smoothly with zero heavy tooling."*
- *"Hard budgets, loaded on demand -- never dump chat logs or bloat context."*
- *"Knowledge flows one way, drafts stay quarantined -- the agent never accidentally builds unapproved ideas."*
- *"Git keeps the truth of every code line; `goat/` keeps only decisions (`adrs/`), contracts (`specs/` or `briefs/`), and real run receipts (`tracks/`) -- never hand-written status lines."*
- *"Never trust LLM memory: lock core rules with zero-dependency checks and strict `0`/`1`/`2` exit codes."*
- *"Humans approve at two gates; the agent records the trail and proves it passes."*
- *"Start light and compose capabilities -- add playbooks and checks only when the project hits a real problem."*

| Conversation Stage | Where the Trail Goes | Who Records It |
| :--- | :--- | :--- |
| Unapproved or deferred idea | `goat/map/rfcs/open/` (or `rejected/` to avoid repeating) | Agent (after Gate 1 or deferral) |
| Deep open discussion (no idea yet) | `goat/map/rfcs/threads/` | Opt-in only (user asks or confirms; never dump routine Q&A) |
| Chosen direction and rationale | `goat/map/adrs/YYYY-MM-DD-<slug>.md` (alternatives optional) | Agent automatically on Gate 1 approval |
| Active contract | `goat/map/specs/` or `goat/map/briefs/` | Agent automatically on Gate 1 approval |
| Execution and proof | `goat/tracks/<track>/<id>/{plan.md,runs/*.md}` | Machine receipt via `baa check --record <track>/<id>` |

## The Cliff vs. the Trail

<table>
  <tr>
    <th width="50%">Without Goatmap: Free-soloing the cliff</th>
    <th width="50%">With Goatmap: On the marked trail</th>
  </tr>
  <tr>
    <td valign="top"><strong>Context bloat:</strong> One giant instruction file mixes rules, active tasks, style notes, and wishful thinking until the agent stops reading it.</td>
    <td valign="top"><strong>Budgeted router:</strong> <code>AGENTS.md</code> stays <code>&lt;= 80</code> lines and routes to <code>LAWS.md</code>, <code>TRAIL.md</code>, and <code>LEGEND.md</code>; task playbooks load only on demand from <code>goat/craft/</code>.</td>
  </tr>
  <tr>
    <td valign="top"><strong>Coding unreviewed ideas:</strong> An agent spots a stray brainstorm note and builds the whole feature straight from scratch.</td>
    <td valign="top"><strong>Quarantined RFCs &amp; threads:</strong> Free-form discussions stay in <code>goat/map/rfcs/threads/</code> and unapproved ideas in <code>goat/map/rfcs/open/</code> (inbound canonical links blocked). Agents build only from approved specs and dated ADRs.</td>
  </tr>
  <tr>
    <td valign="top"><strong>Stale checkboxes:</strong> Markdown files proudly say <code>Status: DONE</code> weeks after the code drifted or the plan changed.</td>
    <td valign="top"><strong>Derived status:</strong> Hand-written <code>Status:</code> lines are forbidden. <code>baa status</code> derives state from raw <code>Plan-SHA</code> hashes and real git commits.</td>
  </tr>
  <tr>
    <td valign="top"><strong>Silent drift &amp; leaks:</strong> Sensitive configs get rewritten quietly, secrets sneak into commits, and doc links rot silently.</td>
    <td valign="top"><strong>Hard gates:</strong> <code>markdown-dag</code>, <code>camp-guard</code>, <code>safety</code>, <code>protected-files</code>, <code>tracks-health</code>, <code>branch-guard</code>, and <code>gear-checks</code> run via the plugin script, GitHub Action (<code>action.yml</code>), or optional <code>.githooks/pre-commit</code>.</td>
  </tr>
  <tr>
    <td valign="top"><strong>Research sprawl:</strong> PDFs, citations, and takeaways tangle together until nobody knows which paper said what.</td>
    <td valign="top"><strong><code>lab</code> field library:</strong> Root <code>literature/</code> separates gitignored <code>archive/</code> originals from tracked <code>findings/</code>, <code>surveys/</code>, and <code>sources.bib</code>.</td>
  </tr>
</table>

## 30-Second Climb

Install Goatmap once as an agent plugin (Python `>= 3.11`, zero runtime dependencies, no PyPI package required) and run `skills/goat-trail/scripts/baa.py` directly, or run `uses: dieps13/goatmap@v0.6.0` in GitHub Actions CI (`action.yml`). Optional standalone CLI install from GitHub:

```sh
uvx --from git+https://github.com/dieps13/goatmap.git baa --version
pip install git+https://github.com/dieps13/goatmap.git
```

Pick your trail and scaffold `goat/`:

```sh
baa init                                   # Software delivery (prod, guided, both)
baa init --profile lab --mode guided       # Research repo with literature/
baa init --profile rnd --mode guided       # Hybrid robotics/R&D (specs + briefs + literature)
baa init --with briefs,literature          # Custom capability subset
baa init --local                           # Zero-footprint trial inside goat/ only
baa init --dry-run                         # Preview every file before writing
```

Check your footing:

```sh
baa status
baa check
```

Example output from a clean climb:

```text
[PASS] markdown-dag (0 issues, 0.15s)
[PASS] camp-guard (0 issues, 0.00s)
[PASS] safety (0 issues, 0.17s)
[PASS] protected-files (0 issues, 0.15s)
[PASS] tracks-health (0 issues, 0.25s)
[PASS] branch-guard (0 issues, 0.08s)
[PASS] gear-checks (0 issues, 0.42s)
SUMMARY: PASS (7 passed, 0 failed, 0 errors)
```

### Or Let Your AI Agent Set It Up (Copy & Paste)

Prefer letting your agent interview you and wire things up instead of reading every option? Copy one prompt:

**New project (Greenfield):**

```text
Read https://github.com/dieps13/goatmap/blob/main/skills/goat-trail/SKILL.md and https://github.com/dieps13/goatmap/blob/main/skills/goat-trail/references/setup-interview.md, inspect this repo, ask me up to 3 quick questions, propose a Gate 1 plan, then install Goatmap, run baa init, add matching packs without overwriting existing files, and verify by running baa check and reporting exit codes.
```

**Existing codebase (Brownfield refactor):**

```text
Follow https://github.com/dieps13/goatmap/blob/main/skills/goat-scout/SKILL.md to scout this repo, show me the Markdown briefing, hotspot/blast-radius summary, and pre-flight report, then help me run baa init and verify by running baa check and reporting exit codes.
```

**Add `packs/` selectively (Mods style):**

```text
Read https://github.com/dieps13/goatmap/blob/main/packs/README.md, inspect this repo, propose a Gate 1 plan, copy only matching packs/craft and packs/checks items without overwriting existing rules, and verify by running baa check and reporting exit codes.
```

<sub>Security note: prefer installing the plugin locally (or replace <code>main</code> with a pinned release tag once tagged), and review the Gate 1 plan before your agent installs tools or writes files.</sub>

## Anatomy of a Goat Trail

One clean folder holds the entire map. Nothing leaks across your repository unless you invite it:

```text
AGENTS.md                   # Short session-start router (<= 80 lines)
.githooks/pre-commit        # Optional (--hooks): runs fast checks before commit
goat/
  config.toml               # Active profile, mode, reviewer, budgets, commands
  LAWS.md                   # Hard rules and safety invariants (<= 100 lines)
  TRAIL.md                  # 2-Gate workflow and closing steps (<= 120 lines)
  LEGEND.md                 # Shared glossary and DAG overview (<= 100 lines)
  craft/                    # On-demand playbooks (zero outbound links)
  map/
    specs/                  # Normative release and feature contracts
    adrs/                   # Append-only dated architecture decisions
    rfcs/                   # Non-normative ideas (folder name is the sole status)
      threads/              # Quarantined free-form discussions (no canonical links)
      open/                 # Quarantined unapproved proposals (never implement directly)
      promoted/             # Historical proposals promoted via a dated ADR (leaf)
      rejected/             # Archived declined proposals to avoid repeating (leaf)
    briefs/                 # Research briefs (lab profile only)
  tracks/                   # Append-only build/debug (or survey/lab/deliver) runs
  gear/                     # Repo-specific Python checks run by gear-checks
  camp/                     # Ephemeral gitignored CLI-only storage (TTL pruned)
    logs/                   # CLI runtime logs (*.log only)
    cache/                  # CLI JSON caches (*.json only)
literature/                 # Created in lab profile (or goat/literature/ with --local)
  sources.bib               # Canonical BibTeX bibliography
  archive/                  # Gitignored original whitepapers (readable PDF names)
  findings/                 # Distilled leaf notes (zero outbound links)
```

| Path | Mountain Role | Rule |
| :--- | :--- | :--- |
| `goat/LAWS.md` | The cliff edges | Rarely changed; hard invariants, budgets, and safety floor |
| `goat/TRAIL.md` | How the herd moves | 2-Gate Batch Autonomy, sizing, review loops, closing checks |
| `goat/LEGEND.md` | Map symbols | Leaf glossary defining every term and exit code |
| `goat/craft/` | Climbing craft | Focused topic guides loaded only when the task needs them |
| `goat/map/` | Topo map | Approved specs, append-only ADRs, and folder-status RFCs |
| `goat/tracks/` | Hoofprints in snow | Append-only plans, run logs, and derived git-backed state |
| `goat/gear/` | Pitons and ropes | Custom Python checks executed automatically by `gear-checks` |
| `goat/camp/` | Overnight bivouac | Ephemeral CLI-only `logs/*.log` and `cache/*.json` |
| `literature/` | Field library | `lab` profile separation of archived originals vs takeaways |

Every Markdown link follows a strict one-way **5-layer DAG** enforced by `markdown-dag`: zero cycles, zero dead anchors, zero stray links into quarantined ideas or task history:

```mermaid
flowchart LR
  L0["README.md"] --> L1["AGENTS.md"]
  L1 --> LAWS["goat/LAWS.md"]
  L1 --> TRAIL["goat/TRAIL.md"]
  L1 --> LEGEND["goat/LEGEND.md"]
  LAWS --> LEGEND
  LAWS --> CRAFT["goat/craft/"]
  TRAIL --> LAWS
  TRAIL --> LEGEND
  TRAIL --> CRAFT
  REL["map/specs/releases/"] --> FEAT["map/specs/features/"]
  REL --> ADR["map/adrs/"]
  FEAT --> ADR
  FEAT --> CRAFT
  ADR --> PROM["map/rfcs/promoted/"]
  TRK["goat/tracks/"] --> REL
  TRK --> FEAT
  TRK --> ADR
  TRK --> CRAFT
```

<sub>Quarantined <code>goat/map/rfcs/{threads,open}/</code> and <code>literature/archive/</code> are blocked from inbound canonical links. <code>LEGEND.md</code>, <code>craft/</code>, <code>rfcs/promoted/</code>, <code>rfcs/rejected/</code>, and <code>literature/findings/</code> are strict leaves (zero outbound links).</sub>

## Pick Your Terrain

Goatmap separates **what you are climbing** (`--profile`) from **how tightly you rope up** (`--mode` and `--reviewer`):

| Axis | Options | What Changes |
| :--- | :--- | :--- |
| **Domain preset** (`--profile`) | `prod` (default), `lab`, `rnd` | Sets `[capabilities]` (`specs`, `briefs`, `literature`); override directly with `--with <caps>` |
| **Control mode** (`--mode`) | `cruise`, `guided` (default), `strict` | `cruise`: safety floor + human-approved commits; `guided`: 2-Gate Batch Autonomy; `strict`: adds `goat/TRAIL.md` to protected files |
| **Reviewer** (`--reviewer`) | `human`, `agent`, `both` (default) | Sets review expectations written into `goat/LAWS.md` and `goat/TRAIL.md` |

Common starting ropes:

```sh
baa init --profile prod --mode cruise --reviewer human    # Fast solo hacking with safety floor
baa init --profile prod --mode guided --reviewer both     # Default 2-Gate software workflow
baa init --profile prod --mode strict --reviewer both     # High-rigor repo locking TRAIL.md
baa init --profile lab --mode guided --reviewer both      # Research repo with literature/
baa init --profile rnd --mode guided --reviewer both      # Hybrid R&D (specs + briefs + literature)
```

## The Craft and Gear Packs

`baa init` packs light on purpose: it scaffolds only `goat/craft/_template.md` so you never drown in rules you do not need. When a trail gets steep, copy only what fits from the opt-in packs:

- **Full index:** [packs/README.md](https://github.com/dieps13/goatmap/blob/main/packs/README.md) (`20` pure-ASCII zero-link playbooks + `9` stdlib Python checks)
- **`prod` starter pack:** `text-style.md`, `naming.md`, `debugging.md`, `commit.md`, `testing.md`, `review.md` plus `floor_guard.py` (and `no_local_paths.py` when hardcoding paths is a risk)
- **`lab` starter pack:** `text-style.md`, `env-and-config.md`, `citations.md`, `survey.md`, `data-hygiene.md`, `experiments.md` plus `bib_citekey_parity.py`, `archive_naming.py`, and `one_way_src_boundary.py`

Copy playbooks from `packs/craft/<name>.md` into `goat/craft/`, and copy automated checks from `packs/checks/<name>.py` into `goat/gear/`.

## Bring the Goat into Your Agent

Two focused skills share thin manifests under `./skills/` with zero duplicated prompt files: [skills/goat-trail/SKILL.md](https://github.com/dieps13/goatmap/blob/main/skills/goat-trail/SKILL.md) (bootstrap, setup interview, daily operation, and `scripts/baa.py`) and [skills/goat-scout/SKILL.md](https://github.com/dieps13/goatmap/blob/main/skills/goat-scout/SKILL.md) (headless brownfield reconnaissance and `scripts/scout.py`). No separate PyPI or `pip` install is needed when installed as a plugin repo; add `uses: dieps13/goatmap@v0.6.0` to downstream GitHub Actions CI to run `action.yml`.

**Claude Code** (two prompts):

```text
/plugin marketplace add dieps13/goatmap
/plugin install goatmap@goatmap
```

**Gemini CLI:**

```sh
gemini extensions install https://github.com/dieps13/goatmap
```

**Antigravity CLI:**

```sh
agy plugin install https://github.com/dieps13/goatmap
```

| Client | Manifest / Config |
| :--- | :--- |
| Claude Code | `.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json` |
| Codex | `.codex-plugin/plugin.json` |
| Cursor | `.cursor-plugin/plugin.json` |
| OpenCode | `opencode.json` (`"skills": ["./skills"]`) |
| Gemini CLI / Antigravity | `gemini-extension.json` (plus `skills/goat-trail/SKILL.md`) |
| Any other skill-capable agent | Load `skills/goat-trail/SKILL.md` directly |

## CLI Reference

| Command | Key Flags | Purpose |
| :--- | :--- | :--- |
| `baa init` | `--profile {prod,lab,rnd}`, `--with <caps>`, `--mode {cruise,guided,strict}`, `--reviewer {human,agent,both}`, `--hooks`, `--protect-main`, `--protect-after-tag <glob>`, `--local`, `--dry-run`, `--force` | Scaffold `goat/` (plus root `literature/` when `literature` enabled), composed rules, config, and optional `.githooks/pre-commit` (`--hooks`) |
| `baa status` | `--all`, `--map` | Read-only health report: active policy, derived `goat/tracks/` states, git summary, optional symbol map |
| `baa check` | `--fast`, `--only <id>`, `--allow-protected`, `--allow-main`, `--record <track>`, `--actor <name>` | Run the 7 core checks plus `[commands]`; `--record` writes a verified receipt under `runs/` (full check only) |

- **Global flags:** `-C <dir>` / `--directory <dir>`, `--json`, `--debug`, `--version`
- **Exit codes:** `0` pass, `1` blocking violation, `2` config, tool, or safety error (never masked as `0`)
- **Protected file override:** Set `GOAT_ALLOW_PROTECTED=1` (or pass `--allow-protected`) only after human approval of the diff
- **Protected branch override:** Set `GOAT_ALLOW_MAIN=1` (or pass `--allow-main`) only after human approval when `[git].protect_branches` is active

<details>
<summary><strong>Developing Goatmap itself</strong> (local setup and verification suite)</summary>

<br />

| Path | Purpose |
| :--- | :--- |
| `src/goatmap/` | Python `>= 3.11` stdlib-only package (`core`, `assets`, `gates`, `cli`) |
| `packs/` | Opt-in craft playbooks (`craft/`) and reusable check scripts (`checks/`) |
| `skills/` | Shared agent skills (`skills/goat-trail/SKILL.md`, `skills/goat-scout/SKILL.md`) and references |
| `tests/` | Unit and end-to-end tests (`pytest`) |
| `goat/` | Self-hosted Goatmap governance for this repository |
| `.github/assets/` | Mascot and minimalist logo assets |

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"
.venv\Scripts\ruff.exe check .
.venv\Scripts\pyright.exe
.venv\Scripts\tach.exe check
.venv\Scripts\pytest.exe -q
.venv\Scripts\baa.exe status
.venv\Scripts\baa.exe check
```

</details>

## FAQ

**Why "Goatmap"?**
Because a roadmap draws a straight line through imaginary flat ground. Real software and research repos are steep, rocky cliffs, so a mountain goat picks the safe ledges and leaves a map behind.

**Why is the CLI called `baa`?**
It is the sound a mountain goat makes when it spots a loose rock. Three letters, impossible to confuse with Google Maps, and free of `PATH` collisions on developer machines (`baa init`, `baa status`, `baa check`).

**Why only 3 commands and zero runtime dependencies?**
Every extra command or third-party dependency is another loose rock on the ledge. `baa init`, `baa status`, and `baa check` run on bare Python `>= 3.11` stdlib and fit inside any agent's head in ten seconds.

**Can I try it without touching my team's repo root?**
Yes. Run `baa init --local`. Everything stays inside `goat/` (even `goat/literature/` in `lab` mode), and `goat/` is added to local `.git/info/exclude`.

**Why does `baa status` refuse hand-written `Status: DONE` lines?**
Because stale checkboxes lie. `baa status` hashes the raw bytes of `plan.md` (`Plan-SHA`) and checks whether the recorded commit exists in git. If the plan moves underneath a run, the item immediately flips to `STALE`.

**Does Goatmap use Goatmap?**
Yes. This repository governs itself with `goat/`, enforces its own `AGENTS.md` and `LAWS.md` budgets, runs `gear-checks` on its own docs, and validates every push with `baa check` on both Linux and Windows.

## For AI Agents

Start with [AGENTS.md](https://github.com/dieps13/goatmap/blob/main/AGENTS.md). Release history lives in [CHANGELOG.md](https://github.com/dieps13/goatmap/blob/main/CHANGELOG.md).

## License

Released under the [MIT License](https://github.com/dieps13/goatmap/blob/main/LICENSE).
