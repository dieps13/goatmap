<p align="center">
  <img src="https://raw.githubusercontent.com/dieps13/show-me-the-goat/main/.github/assets/mascot.png" alt="Show Me The Goat Mascot" width="210" />
</p>

<h1 align="center">Show Me The Goat</h1>

<p align="center">
  <strong>Talk is cheap. Show me the goat.</strong><br />
  <em>When an AI agent says "done", ask where the mountain goat left its trail.</em>
</p>

<p align="center">
  <a href="https://github.com/dieps13/show-me-the-goat/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/dieps13/show-me-the-goat/ci.yml?branch=main&amp;style=flat-square&amp;label=ci&amp;labelColor=071e26&amp;color=129692" alt="CI status" /></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-0b5f66?style=flat-square&amp;labelColor=071e26" alt="Python 3.11+" />
  <img src="https://img.shields.io/badge/dependencies-0%20stdlib%20only-129692?style=flat-square&amp;labelColor=071e26" alt="Zero runtime dependencies" />
  <img src="https://img.shields.io/badge/works%20with-5%2B%20agents-0b5f66?style=flat-square&amp;labelColor=071e26" alt="Works with 5+ agents" />
  <a href="https://github.com/dieps13/show-me-the-goat/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-MIT-0b5f66?style=flat-square&amp;labelColor=071e26" alt="MIT license" /></a>
</p>

<p align="center">
  <strong>Plugin-first &middot; 0 dependencies &middot; 7 core gates &middot; 20 playbooks &amp; 9 checks</strong><br />
  <sub>No PyPI install &middot; Agent invokes Python 3.11+ stdlib automatically &middot; GitHub Action CI included</sub>
</p>

<p align="center">
  <a href="#show-me-the-goat">The Story</a> &middot;
  <a href="#the-cliff-vs-the-trail">Before / After</a> &middot;
  <a href="#30-second-climb">Quickstart</a> &middot;
  <a href="#anatomy-of-a-goat-trail">Trail Anatomy</a> &middot;
  <a href="#pick-your-terrain">Capabilities</a> &middot;
  <a href="#the-craft-and-gear-packs">Packs</a> &middot;
  <a href="#under-the-hood">Under the Hood</a> &middot;
  <a href="#faq">FAQ</a>
</p>

---

## Show Me The Goat

Linus Torvalds said *"Talk is cheap. Show me the code."* In the era of AI agents, **code is cheap too**. An agent can dump 400 lines in five seconds and confidently tell you *"All done."*

What stays rare is **proof you can follow**: clean context, recorded decisions, and checks that actually ran.

And no -- not the sports acronym. **The mountain goat** -- the animal that crosses an 80-degree cliff face on coin-sized ledges and marks the trail for the rest of the herd.

Left unsupervised, AI coding and research agents do the opposite. They bloat `AGENTS.md` into a 900-line junk drawer, implement half-baked brainstorms, link docs in endless circles, write `Status: DONE` by hand and forget to update it, leak local paths or secrets, and dump raw PDFs right next to half-finished notes.

**Show Me The Goat** puts the mountain goat inside your repository. Everything lives in one self-contained `goat/` directory guarded by a deterministic launcher that your agent and CI run under the hood (`init`, `status`, `check`). Every cliff edge is marked. Every core file stays budgeted. Next time an agent claims *"all done"*, you have one answer: **show me the goat** -- show me the decision, the contract, the trail, and the green receipt.

## Design Philosophy: Leave a Trail

> "AI writes code fast, forgets rules early, and lets projects rot quietly. Show Me The Goat makes the agent leave a clear trail behind it."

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
| Execution and proof | `goat/tracks/<track>/<id>/{plan.md,runs/*.md}` | Machine receipt via `check --record <track>/<id>` |

## The Cliff vs. the Trail

<table>
  <tr>
    <th width="50%">Without Show Me The Goat: Free-soloing the cliff</th>
    <th width="50%">With Show Me The Goat: On the marked trail</th>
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
    <td valign="top"><strong>Derived status:</strong> Hand-written <code>Status:</code> lines are forbidden. Status is derived from raw <code>Plan-SHA</code> hashes and real git commits.</td>
  </tr>
  <tr>
    <td valign="top"><strong>Silent drift &amp; leaks:</strong> Sensitive configs get rewritten quietly, secrets sneak into commits, and doc links rot silently.</td>
    <td valign="top"><strong>Hard gates:</strong> <code>markdown-dag</code>, <code>camp-guard</code>, <code>safety</code>, <code>protected-files</code>, <code>tracks-health</code>, <code>branch-guard</code>, and <code>gear-checks</code> run automatically via the plugin launcher or GitHub Action (<code>action.yml</code>).</td>
  </tr>
  <tr>
    <td valign="top"><strong>Research sprawl:</strong> PDFs, citations, and takeaways tangle together until nobody knows which paper said what.</td>
    <td valign="top"><strong><code>literature</code> capability:</strong> Root <code>literature/</code> separates gitignored <code>archive/</code> originals from tracked <code>findings/</code> and <code>sources.bib</code>.</td>
  </tr>
</table>

## 30-Second Climb

No PyPI package, no manual CLI install, no virtualenv setup. Install the plugin once; your agent invokes `skills/goat-trail/scripts/baa.py` automatically using Python `>= 3.11` stdlib only.

### 1. Install the Plugin

**Antigravity CLI:**

```sh
agy plugin install https://github.com/dieps13/show-me-the-goat
```

**Claude Code:**

```text
/plugin marketplace add dieps13/show-me-the-goat
/plugin install show-me-the-goat@show-me-the-goat
```

**Gemini CLI:**

```sh
gemini extensions install https://github.com/dieps13/show-me-the-goat
```

| Client | Manifest / Config |
| :--- | :--- |
| Claude Code | `.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json` |
| Codex | `.codex-plugin/plugin.json` |
| Cursor | `.cursor-plugin/plugin.json` |
| OpenCode | `opencode.json` (`"skills": ["./skills"]`) |
| Gemini CLI / Antigravity | `gemini-extension.json` (plus `skills/goat-trail/SKILL.md`) |
| Any other skill-capable agent | Load `skills/goat-trail/SKILL.md` directly |

Two focused skills live under `./skills/`: [skills/goat-trail/SKILL.md](https://github.com/dieps13/show-me-the-goat/blob/main/skills/goat-trail/SKILL.md) (bootstrap, setup interview, daily operation) and [skills/goat-scout/SKILL.md](https://github.com/dieps13/show-me-the-goat/blob/main/skills/goat-scout/SKILL.md) (brownfield reconnaissance).

### 2. Talk to Your Agent (Copy & Paste)

Ask your agent to set up Show Me The Goat and tailor it to your repository:

**New project (Greenfield):**

```text
Use skills/goat-trail/SKILL.md and skills/goat-trail/references/setup-interview.md to inspect this repo, ask me up to 3 quick questions, propose a Gate 1 plan, scaffold goat/ with matching capabilities, copy matching packs without overwriting existing files, and verify by running checks and reporting exit codes.
```

**Existing codebase (Brownfield refactor):**

```text
Use skills/goat-scout/SKILL.md to scout this repo, show me the Markdown briefing, hotspot/blast-radius summary, and pre-flight report, then propose a Gate 1 plan to scaffold goat/ and verify checks with exact exit codes.
```

**Add `packs/` selectively (Mods style):**

```text
Read https://github.com/dieps13/show-me-the-goat/blob/main/packs/README.md, inspect this repo, propose a Gate 1 plan, copy only matching packs/craft and packs/checks items without overwriting existing rules, and verify checks with exact exit codes.
```

<sub>Security note: prefer the locally installed plugin (or replace <code>main</code> with tag <code>v0.7.0</code>), and review the Gate 1 plan before your agent writes files.</sub>

### 3. Add GitHub Actions CI (Optional)

Run the exact same 7 core gates plus your `goat/gear/` checks on every PR without installing any package:

```yaml
- uses: dieps13/show-me-the-goat@v0.7.0
```

## Anatomy of a Goat Trail

One clean folder holds the entire map. Nothing leaks across your repository unless you enable the capability:

```text
AGENTS.md                   # Short session-start router (<= 80 lines)
goat/
  config.toml               # Minimal runtime-effective config (capabilities, protected, commands)
  LAWS.md                   # Hard rules and safety invariants (<= 100 lines)
  TRAIL.md                  # 2-Gate workflow and closing steps (<= 120 lines)
  LEGEND.md                 # Shared glossary and DAG overview (<= 100 lines)
  craft/                    # On-demand playbooks (zero outbound links)
  map/
    specs/                  # Normative release/feature contracts (when specs = true)
    briefs/                 # Research briefs and synthesis tables (when briefs = true)
    adrs/                   # Append-only dated architecture decisions
    rfcs/                   # Non-normative ideas (folder name is the sole status)
      threads/              # Quarantined free-form discussions (no canonical links)
      open/                 # Quarantined unapproved proposals (never implement directly)
      promoted/             # Historical proposals promoted via a dated ADR (leaf)
      rejected/             # Archived declined proposals to avoid repeating (leaf)
  tracks/                   # Append-only debug + capability tracks (build, lab, deliver, survey)
  gear/                     # Repo-specific Python checks run by gear-checks
  camp/                     # Ephemeral gitignored runtime storage (TTL pruned)
    logs/                   # Runtime logs (*.log only)
    cache/                  # JSON caches (*.json only)
literature/                 # Created when literature = true (or goat/literature/ with --local)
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
| `goat/map/` | Topo map | Approved specs/briefs, append-only ADRs, folder-status RFCs |
| `goat/tracks/` | Hoofprints in snow | Append-only plans, run receipts, and derived git-backed state |
| `goat/gear/` | Pitons and ropes | Custom Python checks executed automatically by `gear-checks` |
| `goat/camp/` | Overnight bivouac | Ephemeral `logs/*.log` and `cache/*.json` |
| `literature/` | Field library | Optional separation of archived PDFs vs distilled takeaways |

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

Instead of rigid presets, Show Me The Goat starts with a lean core backbone (`LAWS.md`, `TRAIL.md`, `LEGEND.md`, `adrs/`, `rfcs/`, `craft/`, `gear/`, `debug` track) and lets you toggle 3 independent `[capabilities]`:

| Capability | What It Adds |
| :--- | :--- |
| **`specs`** *(default on)* | `goat/map/specs/` + `build` plan track for software delivery |
| **`briefs`** | `goat/map/briefs/` + `lab` and `deliver` tracks for experiments and deliverables |
| **`literature`** | `literature/{sources.bib,archive/,findings/}` + `survey` log track for papers |

Toggle any combination (for example, software only: `specs`; research: `briefs,literature`; hybrid robotics/R&D: `specs,briefs,literature`; core-only trial: `none`). Generated `goat/config.toml` holds only runtime-effective settings -- zero dead preset labels:

```toml
version = 2

[capabilities]
specs = true
briefs = false
literature = false

[protected]
files = ["goat/config.toml", "goat/LAWS.md"]

[commands]
fast = []
full = []
```

At setup time, your agent also picks an init-time control mode (`cruise`, `guided`, or `strict`) and reviewer policy (`human`, `agent`, or `both`) to render `LAWS.md`, `TRAIL.md`, and initial `[protected].files`. Optional `[budgets]`, `[dag]`, `[camp]`, `[tracks]`, and `[git]` tables are supported whenever you want to override defaults.

## The Craft and Gear Packs

Initialization packs light on purpose: it scaffolds only `goat/craft/_template.md` so you never drown in rules you do not need. When a trail gets steep, copy only what fits from the opt-in packs:

- **Full index:** [packs/README.md](https://github.com/dieps13/show-me-the-goat/blob/main/packs/README.md) (`20` pure-ASCII zero-link playbooks + `9` stdlib Python checks)
- **Software (`specs`) starter:** `text-style.md`, `naming.md`, `debugging.md`, `commit.md`, `testing.md`, `review.md` plus `floor_guard.py` (and `no_local_paths.py` when hardcoding paths is a risk)
- **Research (`briefs`/`literature`) starter:** `text-style.md`, `env-and-config.md`, `citations.md`, `survey.md`, `data-hygiene.md`, `experiments.md` plus `bib_citekey_parity.py`, `archive_naming.py`, and `one_way_src_boundary.py`

Copy playbooks from `packs/craft/<name>.md` into `goat/craft/`, and copy automated checks from `packs/checks/<name>.py` into `goat/gear/`.

## Under the Hood

Agents and `action.yml` both invoke one zero-dependency launcher: `python "<skill-dir>/scripts/baa.py"`. Example output from a clean check:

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

| Subcommand | Key Flags | Purpose |
| :--- | :--- | :--- |
| `baa init` | `--with <caps>`, `--mode {cruise,guided,strict}`, `--reviewer {human,agent,both}`, `--protect-main`, `--protect-after-tag <glob>`, `--local`, `--dry-run`, `--force` | Scaffold `goat/`, optional `literature/`, minimal `goat/config.toml`, and rendered `LAWS.md`/`TRAIL.md` (`--with` accepts `specs,briefs,literature` or `none`). |
| `baa status` | `--all`, `--map` | Read-only health report: enabled `capabilities`, derived `goat/tracks/` states, git summary, optional symbol map. |
| `baa check` | `--fast`, `--only <id>`, `--allow-protected`, `--allow-main`, `--record <track>`, `--actor <name>` | Run the 7 core checks plus `[commands]`; `--record` writes a verified receipt under `runs/` (full check only). |

- **Global flags:** `-C <dir>` / `--directory <dir>`, `--json`, `--debug`, `--version`
- **Exit codes:** `0` pass, `1` blocking violation, `2` config, tool, or safety error (never masked as `0`)
- **Overrides (human approval required):** `GOAT_ALLOW_PROTECTED=1` / `--allow-protected` and `GOAT_ALLOW_MAIN=1` / `--allow-main`

<details>
<summary><strong>Developing Show Me The Goat itself</strong> (local setup and verification suite)</summary>

<br />

| Path | Purpose |
| :--- | :--- |
| `src/goatmap/` | Python `>= 3.11` stdlib-only engine (`core`, `assets`, `gates`, `cli`) |
| `packs/` | Opt-in craft playbooks (`craft/`) and reusable check scripts (`checks/`) |
| `skills/` | Shared agent skills (`goat-trail`, `goat-scout`) and `scripts/baa.py` |
| `tests/` | Unit and end-to-end tests (`pytest`) |
| `goat/` | Self-hosted governance for this repository |
| `.github/assets/` | Mascot and minimalist logo assets |

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install "ruff>=0.11" "pyright>=1.1.390" "pytest>=8.3" "tach>=0.30"
.venv\Scripts\ruff.exe check .
.venv\Scripts\pyright.exe
.venv\Scripts\tach.exe check
.venv\Scripts\pytest.exe -q
.venv\Scripts\python.exe skills/goat-trail/scripts/baa.py status
.venv\Scripts\python.exe skills/goat-trail/scripts/baa.py check
```

</details>

## FAQ

**Why "Show Me The Goat"?**
It riffs on *"Talk is cheap. Show me the code."* When AI agents write code in seconds, what matters is the trail left behind -- not the sports acronym, but the mountain goat that picks safe ledges and leaves proof everyone can follow.

**Do I need PyPI or manual CLI commands?**
No. Install the plugin once and talk to your agent. The agent runs `skills/goat-trail/scripts/baa.py` automatically using Python `>= 3.11` stdlib only, and GitHub Actions CI runs `uses: dieps13/show-me-the-goat@v0.7.0`.

**Why is the internal launcher called `baa`?**
It is the sound a mountain goat makes when it spots a loose rock. Three letters, easy to read in logs and CI output.

**Can I try it without touching my team's repo root?**
Yes. Ask your agent for local mode (`--local`). Everything stays inside `goat/` (even `goat/literature/` when `literature` is enabled), and `goat/` is added to local `.git/info/exclude`.

**Why does Show Me The Goat refuse hand-written `Status: DONE` lines?**
Because stale checkboxes lie. `status` hashes the raw bytes of `plan.md` (`Plan-SHA`) and checks whether the recorded commit exists in git. If the plan moves underneath a run, the item immediately flips to `STALE`.

**Migrating from `goatmap`, earlier CLI, or `profile` setups?**
Show Me The Goat (formerly `goatmap`) evolved from a standalone CLI to Skills-First while keeping the exact same deterministic checks under `scripts/baa.py` and `action.yml`. Reinstall from `dieps13/show-me-the-goat`, remove legacy `profile`, `mode`, and `reviewer` keys from `goat/config.toml`, and declare `[capabilities]` (`specs`, `briefs`, `literature`) explicitly (see `CHANGELOG.md` for full steps).
