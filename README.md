<p align="center">
  <img src="assets/mascot.jpg" alt="GoatMap Mascot" width="210" />
</p>

<h1 align="center">GoatMap</h1>

<p align="center">
  <em>AI agents love walking off cliffs. Give them a mountain goat.</em>
</p>

<p align="center">
  <a href="https://github.com/dieps13/goat-map/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/dieps13/goat-map/ci.yml?branch=main&amp;style=flat-square&amp;color=2f855a&amp;label=ci" alt="CI status" /></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-1f2937?style=flat-square" alt="Python 3.11+" />
  <img src="https://img.shields.io/badge/dependencies-0%20stdlib%20only-2f855a?style=flat-square" alt="Zero runtime dependencies" />
  <img src="https://img.shields.io/badge/works%20with-5%2B%20agents-1f2937?style=flat-square" alt="Works with 5+ agents" />
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-1f2937?style=flat-square" alt="MIT license" /></a>
</p>

<p align="center">
  <a href="#the-mountain-goat-story">The Story</a> &middot;
  <a href="#the-cliff-vs-the-trail">Before / After</a> &middot;
  <a href="#30-second-climb">Quickstart</a> &middot;
  <a href="#anatomy-of-a-goat-trail">Trail Anatomy</a> &middot;
  <a href="#pick-your-terrain">Profiles &amp; Modes</a> &middot;
  <a href="#the-craft-and-gear-catalog">Catalog</a> &middot;
  <a href="#bring-the-goat-into-your-agent">Agent Skill</a> &middot;
  <a href="#cli-reference">CLI</a> &middot;
  <a href="#faq">FAQ</a>
</p>

<table align="center">
  <tr>
    <td align="center" width="25%"><h3>3 commands</h3><code>init</code>, <code>status</code>, <code>check</code><br /><sub>strict exit codes <code>0</code>, <code>1</code>, <code>2</code></sub></td>
    <td align="center" width="25%"><h3>0 dependencies</h3>Python <code>&gt;= 3.11</code> stdlib only<br /><sub>Windows, macOS, and Linux</sub></td>
    <td align="center" width="25%"><h3>5 core gates</h3>one-way Markdown DAG &amp; safety<br /><sub>plus custom checks in <code>goat/gear/</code></sub></td>
    <td align="center" width="25%"><h3>20 + 7 catalog</h3>playbooks &amp; stdlib checks<br /><sub>opt-in packs for <code>prod</code> and <code>lab</code></sub></td>
  </tr>
</table>

---

## The Mountain Goat Story

A mountain goat crosses an 80-degree cliff face on ledges the size of a coin -- and leaves a clear trail the rest of the herd can follow without slipping.

Left unsupervised, AI coding and research agents do the opposite. They bloat `AGENTS.md` into a 900-line junk drawer, implement half-baked brainstorms, link docs in endless circles, write `Status: DONE` by hand and forget to update it, leak local paths or secrets, and dump raw PDFs right next to half-finished notes.

**GoatMap** puts the mountain goat inside your repository. Everything lives in one self-contained `goat/` directory guarded by a deterministic 3-command CLI (`gmap init`, `gmap status`, `gmap check`). Every cliff edge is marked. Every core file stays budgeted. Every green check is earned, not guessed.

## The Cliff vs. the Trail

<table>
  <tr>
    <th width="50%">Without GoatMap: Free-soloing the cliff</th>
    <th width="50%">With GoatMap: On the marked trail</th>
  </tr>
  <tr>
    <td valign="top"><strong>Context bloat:</strong> One giant instruction file mixes rules, active tasks, style notes, and wishful thinking until the agent stops reading it.</td>
    <td valign="top"><strong>Budgeted router:</strong> <code>AGENTS.md</code> stays <code>&lt;= 80</code> lines and routes to <code>LAWS.md</code>, <code>TRAIL.md</code>, and <code>LEGEND.md</code>; task playbooks load only on demand from <code>goat/craft/</code>.</td>
  </tr>
  <tr>
    <td valign="top"><strong>Coding unreviewed ideas:</strong> An agent spots a stray brainstorm note and builds the whole feature straight from scratch.</td>
    <td valign="top"><strong>Quarantined RFCs:</strong> Unapproved ideas stay isolated in <code>goat/map/rfcs/open/</code> (inbound links blocked). Agents build only from approved specs and dated ADRs.</td>
  </tr>
  <tr>
    <td valign="top"><strong>Stale checkboxes:</strong> Markdown files proudly say <code>Status: DONE</code> weeks after the code drifted or the plan changed.</td>
    <td valign="top"><strong>Derived status:</strong> Hand-written <code>Status:</code> lines are forbidden. <code>gmap status</code> derives state from raw <code>Plan-SHA</code> hashes and real git commits.</td>
  </tr>
  <tr>
    <td valign="top"><strong>Silent drift &amp; leaks:</strong> Sensitive configs get rewritten quietly, secrets sneak into commits, and doc links rot silently.</td>
    <td valign="top"><strong>Hard gates:</strong> <code>markdown-dag</code>, <code>camp-guard</code>, <code>safety</code>, <code>protected-files</code>, and <code>gear-checks</code> run locally and in <code>.githooks/pre-commit</code>.</td>
  </tr>
  <tr>
    <td valign="top"><strong>Research sprawl:</strong> PDFs, citations, and takeaways tangle together until nobody knows which paper said what.</td>
    <td valign="top"><strong><code>lab</code> field library:</strong> Root <code>literature/</code> separates gitignored <code>archive/</code> originals from tracked <code>findings/</code>, <code>surveys/</code>, and <code>sources.bib</code>.</td>
  </tr>
</table>

## 30-Second Climb

Install `gmap` with Python `>= 3.11` (zero runtime dependencies):

```sh
pip install git+https://github.com/dieps13/goat-map.git
```

Pick your trail and scaffold `goat/`:

```sh
gmap init                                   # Software delivery (prod, guided, both)
gmap init --profile lab --mode guided       # Research repo with root literature/
gmap init --local                           # Zero-footprint trial inside goat/ only
gmap init --dry-run                         # Preview every file before writing
```

Check your footing:

```sh
gmap status
gmap check
```

Example output from a clean climb:

```text
[PASS] markdown-dag (0 issues, 0.15s)
[PASS] camp-guard (0 issues, 0.00s)
[PASS] safety (0 issues, 0.17s)
[PASS] protected-files (0 issues, 0.15s)
[PASS] gear-checks (0 issues, 0.42s)
SUMMARY: PASS (5 passed, 0 failed, 0 errors)
```

## Anatomy of a Goat Trail

One clean folder holds the entire map. Nothing leaks across your repository unless you invite it:

```text
AGENTS.md                   # Short session-start router (<= 80 lines)
.githooks/pre-commit        # Runs fast checks before every commit
goat/
  config.toml               # Active profile, mode, reviewer, budgets, commands
  LAWS.md                   # Hard rules and safety invariants (<= 100 lines)
  TRAIL.md                  # 2-Gate workflow and closing steps (<= 120 lines)
  LEGEND.md                 # Shared glossary and DAG overview (<= 100 lines)
  craft/                    # On-demand playbooks (zero outbound links)
  map/
    specs/                  # Normative release and feature contracts
    adrs/                   # Append-only dated architecture decisions
    rfcs/{open,promoted,rejected}/
    briefs/                 # Research briefs (lab profile only)
  tracks/                   # Append-only build/debug (or survey/lab/deliver) runs
  gear/                     # Repo-specific Python checks run by gear-checks
  camp/{logs,cache}/        # Ephemeral gitignored CLI storage (TTL pruned)
literature/                 # Created in lab profile (or goat/literature/ with --local)
  sources.bib               # Canonical BibTeX bibliography
  archive/                  # Gitignored original whitepapers (readable PDF names)
  findings/                 # Distilled leaf notes (zero outbound links)
  surveys/                  # Literature search logs and comparisons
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

Every Markdown link follows a strict one-way **5-layer DAG** enforced by `markdown-dag` -- zero cycles, zero dead anchors, zero stray links into quarantined ideas or task history:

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

<sub>Quarantined <code>goat/map/rfcs/open/</code> and <code>literature/archive/</code> are blocked from inbound canonical links. <code>LEGEND.md</code>, <code>craft/</code>, <code>rfcs/promoted/</code>, <code>rfcs/rejected/</code>, and <code>literature/findings/</code> are strict leaves (zero outbound links).</sub>

## Pick Your Terrain

GoatMap separates **what you are climbing** (`--profile`) from **how tightly you rope up** (`--mode` and `--reviewer`):

| Axis | Options | What Changes |
| :--- | :--- | :--- |
| **Domain profile** (`--profile`) | `prod` (default), `lab` | `prod` uses `specs/` and `build`/`debug` tracks; `lab` adds `briefs/`, root `literature/`, and `survey`/`lab`/`deliver` tracks |
| **Control mode** (`--mode`) | `cruise`, `guided` (default), `strict` | `cruise`: safety floor + human-approved commits; `guided`: 2-Gate Batch Autonomy; `strict`: adds `goat/TRAIL.md` to protected files |
| **Reviewer** (`--reviewer`) | `human`, `agent`, `both` (default) | Sets review expectations written into `goat/LAWS.md` and `goat/TRAIL.md` |

Common starting ropes:

```sh
gmap init --profile prod --mode cruise --reviewer human    # Fast solo hacking with safety floor
gmap init --profile prod --mode guided --reviewer both     # Default 2-Gate software workflow
gmap init --profile prod --mode strict --reviewer both     # High-rigor repo locking TRAIL.md
gmap init --profile lab --mode guided --reviewer both      # Research repo with literature/
```

## The Craft and Gear Catalog

`gmap init` packs light on purpose: it scaffolds only `goat/craft/_template.md` so you never drown in rules you do not need. When a trail gets steep, copy only what fits from the opt-in catalog:

- **Full index:** [catalog/README.md](catalog/README.md) (`20` pure-ASCII zero-link playbooks + `7` stdlib Python checks)
- **`prod` starter pack:** `text-style.md`, `naming.md`, `debugging.md`, `commit.md`, `testing.md`, `review.md` plus `floor_guard.py` (and `no_local_paths.py` when hardcoding paths is a risk)
- **`lab` starter pack:** `text-style.md`, `env-and-config.md`, `citations.md`, `survey.md`, `data-hygiene.md`, `experiments.md` plus `bib_citekey_parity.py`, `archive_naming.py`, and `one_way_src_boundary.py`

Copy playbooks from `catalog/craft/<name>.md` into `goat/craft/`, and copy automated checks from `catalog/checks/<name>.py` into `goat/gear/`.

## Bring the Goat into Your Agent

One source of truth -- [skills/goat-map/SKILL.md](skills/goat-map/SKILL.md) -- shared across thin manifests for every supported client with zero duplicated prompt files. Install the `gmap` CLI separately with Python `>= 3.11`.

**Claude Code** (two prompts):

```text
/plugin marketplace add dieps13/goat-map
/plugin install goat-map@goat-map
```

**Gemini CLI:**

```sh
gemini extensions install https://github.com/dieps13/goat-map
```

**Antigravity CLI:**

```sh
agy plugin install https://github.com/dieps13/goat-map
```

| Client | Manifest / Config |
| :--- | :--- |
| Claude Code | `.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json` |
| Codex | `.codex-plugin/plugin.json` |
| Cursor | `.cursor-plugin/plugin.json` |
| OpenCode | `opencode.json` (`"skills": ["./skills"]`) |
| Gemini CLI / Antigravity | `gemini-extension.json` (plus `skills/goat-map/SKILL.md`) |
| Any other skill-capable agent | Load `skills/goat-map/SKILL.md` directly |

## CLI Reference

| Command | Key Flags | Purpose |
| :--- | :--- | :--- |
| `gmap init` | `--profile {prod,lab}`, `--mode {cruise,guided,strict}`, `--reviewer {human,agent,both}`, `--local`, `--dry-run`, `--force` | Scaffold `goat/` (plus root `literature/` for `lab`), composed rules, config, and `.githooks/pre-commit` |
| `gmap status` | `--all`, `--map` | Read-only health report: active policy, derived `goat/tracks/` states, git summary, optional symbol map |
| `gmap check` | `--fast`, `--only <id>`, `--allow-protected` | Run `markdown-dag`, `camp-guard`, `safety`, `protected-files`, `gear-checks`, plus `[commands]` |

- **Global flags:** `-C <dir>` / `--directory <dir>`, `--json`, `--debug`, `--version`
- **Exit codes:** `0` pass, `1` blocking violation, `2` config, tool, or safety error (never masked as `0`)
- **Protected file override:** Set `GOAT_ALLOW_PROTECTED=1` (or pass `--allow-protected`) only after human approval of the diff

<details>
<summary><strong>Developing GoatMap itself</strong> (local setup and verification suite)</summary>

<br />

| Path | Purpose |
| :--- | :--- |
| `src/goatmap/` | Python `>= 3.11` stdlib-only package (`core`, `assets`, `gates`, `cli`) |
| `catalog/` | Opt-in craft playbooks (`craft/`) and reusable check scripts (`checks/`) |
| `skills/` | Single-source agent skill (`skills/goat-map/SKILL.md`) and references |
| `tests/` | Unit and end-to-end tests (`pytest`) |
| `goat/` | Self-hosted GoatMap governance for this repository |
| `assets/` | Mascot and minimalist logo assets |

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"
.venv\Scripts\ruff.exe check .
.venv\Scripts\pyright.exe
.venv\Scripts\tach.exe check
.venv\Scripts\pytest.exe -q
.venv\Scripts\gmap.exe status
.venv\Scripts\gmap.exe check
```

</details>

## FAQ

**Why "GoatMap"?**
Because a roadmap draws a straight line through imaginary flat ground. Real software and research repos are steep, rocky cliffs -- so a mountain goat picks the safe ledges and leaves a map behind.

**Why only 3 commands and zero runtime dependencies?**
Every extra command or third-party dependency is another loose rock on the ledge. `gmap init`, `gmap status`, and `gmap check` run on bare Python `>= 3.11` stdlib and fit inside any agent's head in ten seconds.

**Can I try it without touching my team's repo root?**
Yes. Run `gmap init --local`. Everything stays inside `goat/` (even `goat/literature/` in `lab` mode), and `goat/` is added to local `.git/info/exclude`.

**Why does `gmap status` refuse hand-written `Status: DONE` lines?**
Because stale checkboxes lie. `gmap status` hashes the raw bytes of `plan.md` (`Plan-SHA`) and checks whether the recorded commit exists in git -- if the plan moves underneath a run, the item immediately flips to `STALE`.

**Does GoatMap use GoatMap?**
Yes. This repository governs itself with `goat/`, enforces its own `AGENTS.md` and `LAWS.md` budgets, runs `gear-checks` on its own docs, and validates every push with `gmap check` on both Linux and Windows.

## For AI Agents

Start with [AGENTS.md](AGENTS.md). Release history lives in [CHANGELOG.md](CHANGELOG.md).

## License

Released under the [MIT License](LICENSE).
