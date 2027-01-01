<p align="center">
  <img src=".github/assets/mascot.png" alt="Show Me The Goat Mascot" width="210" />
</p>

<h1 align="center">Show Me The Goat</h1>

<p align="center">
  <strong>Talk is cheap. Show me the goat.</strong><br />
  <em>An AI agent without a trail is just a tourist on a cliff face.</em>
</p>

<p align="center">
  <a href="https://github.com/dieps13/show-me-the-goat/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/dieps13/show-me-the-goat/ci.yml?branch=main&amp;style=flat-square&amp;label=ci&amp;labelColor=081b29&amp;color=00a6b4" alt="CI status" /></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-167db8?style=flat-square&amp;labelColor=081b29" alt="Python 3.11+" />
  <img src="https://img.shields.io/badge/dependencies-0%20stdlib%20only-00a6b4?style=flat-square&amp;labelColor=081b29" alt="Zero runtime dependencies" />
  <img src="https://img.shields.io/badge/works%20with-5%2B%20agents-167db8?style=flat-square&amp;labelColor=081b29" alt="Works with 5+ agents" />
  <a href="https://github.com/dieps13/show-me-the-goat/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-MIT-167db8?style=flat-square&amp;labelColor=081b29" alt="MIT license" /></a>
</p>

<p align="center">
  <strong>Plugin-first &middot; 0 dependencies &middot; 7 core gates &middot; 20 playbooks &amp; 9 checks</strong><br />
  <sub>No package install &middot; Agent invokes Python 3.11+ stdlib automatically &middot; GitHub Action CI included</sub>
</p>

<p align="center">
  <a href="#show-me-the-goat">The Story</a> &middot;
  <a href="#30-second-climb">Quickstart</a> &middot;
  <a href="#how-the-trail-works">How the Trail Works</a> &middot;
  <a href="#pick-your-terrain">Capabilities &amp; Packs</a> &middot;
  <a href="#under-the-hood">Under the Hood</a> &middot;
  <a href="#faq">FAQ</a>
</p>

---

## Show Me The Goat

Linus Torvalds said *"Talk is cheap. Show me the code."* In the age of AI agents, **code is cheap too**. A model can spray 400 lines in five seconds and declare *"All done."* What is expensive now is knowing how you got here, whether the rock actually holds, and where the next session is supposed to step.

No, not the sports acronym. A **mountain goat**. Mountain goats cross near-vertical rock by testing the ledges, remembering the dead ends, and wearing a trail into the cliff. Everyone who climbs after them (the next agent, a teammate, future you) follows the same hoofprints. Yesterday's proof is tomorrow's map.

Without a trail, agents free-solo into chaos: `AGENTS.md` swells into a 900-line junk drawer, half-baked brainstorms get shipped as specs, docs link in circles, hand-written `Status: DONE` lines quietly lie, and secrets or raw PDFs spill everywhere.

**Show Me The Goat** keeps that trail in one self-contained `goat/` folder, guarded under the hood by a zero-dependency launcher (`init`, `status`, `check`) in your agent and CI. Rejected paths stay marked, decisions stay dated, rules stay budgeted, and every completed run leaves a git-backed receipt. Next time an agent says *"all done"*, you do not argue with its memory. You just say: **show me the goat**.

## 30-Second Climb

No manual CLI install, no virtualenv setup. Install the plugin once; your agent invokes `skills/goat-trail/scripts/baa.py` automatically using Python `>= 3.11` stdlib only.

### 1. Install the Plugin

**Antigravity CLI:**

```sh
git clone --depth 1 https://github.com/dieps13/show-me-the-goat.git
agy plugin install ./show-me-the-goat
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

**Other clients:** Codex (`.codex-plugin/plugin.json`), Cursor (`.cursor-plugin/plugin.json`), OpenCode (`opencode.json`), or any skill-capable agent loading the bundled skills directly:
- [skills/goat-trail/SKILL.md](https://github.com/dieps13/show-me-the-goat/blob/main/skills/goat-trail/SKILL.md) (bootstrap, [setup interview](https://github.com/dieps13/show-me-the-goat/blob/main/skills/goat-trail/references/setup-interview.md) at `skills/goat-trail/references/setup-interview.md`, daily operation)
- [skills/goat-scout/SKILL.md](https://github.com/dieps13/show-me-the-goat/blob/main/skills/goat-scout/SKILL.md) (read-only brownfield reconnaissance)

### 2. Talk to Your Agent

Once the plugin is installed, just ask your agent normally:

**New project (Greenfield):**

```text
Use the goat-trail skill to inspect this repo, ask me up to 3 quick questions, propose a Gate 1 plan, set up goat/ with matching capabilities, copy matching packs without overwriting existing files, and run baa check to report exact exit codes.
```

**Existing codebase (Brownfield):**

```text
Use the goat-scout skill to survey this repo, show me the Markdown briefing, hotspot summary, and pre-flight report, then propose a Gate 1 plan to set up goat/ and run baa check with exact exit codes.
```

**Add opt-in packs later:**

```text
Read https://github.com/dieps13/show-me-the-goat/blob/main/packs/README.md, inspect this repo, propose a Gate 1 plan, copy only matching packs/craft and packs/checks items without overwriting existing rules, and run baa check with exact exit codes.
```

<sub>Security note: prefer the locally installed plugin (or replace <code>main</code> with tag <code>v0.9.0</code>), and review the Gate 1 plan before your agent writes files.</sub>

### 3. Add GitHub Actions CI (Optional)

Run the same 7 core gates plus your `goat/gear/` checks on every PR:

```yaml
- uses: actions/checkout@v4
  with:
    fetch-depth: 0
- uses: dieps13/show-me-the-goat@v0.9.0
```

## How the Trail Works

Four rules keep the trail small, honest, and easy for the next session to follow:

- **Hard budgets, loaded on demand:** `AGENTS.md` stays `<= 80` lines and points to `LAWS.md`, `TRAIL.md`, and `LEGEND.md`; topic playbooks in `goat/craft/` load only when relevant.
- **Drafts stay quarantined:** open discussions (`rfcs/threads/`) and unapproved ideas (`rfcs/open/`) cannot be linked from canonical docs, so agents build only from approved specs/briefs and dated ADRs.
- **Derived status, never hand-written:** `Status: DONE` lines are ignored or banned. `baa status` hashes raw `plan.md` bytes (`Plan-SHA`) and checks git commits; if the plan shifts, the item flips to `STALE`.
- **2-Gate autonomy + 7 zero-dependency gates:** humans approve at Gate 1 (plan) and Gate 2 (delivery/commit); the agent executes between them and records proof with `baa check`.

```text
AGENTS.md                   # Session-start router (<= 80 lines)
goat/
  config.toml               # Runtime-effective config (capabilities, protected, commands)
  LAWS.md                   # Hard rules, budgets, and safety floor (<= 100 lines)
  TRAIL.md                  # 2-Gate workflow and closing steps (<= 120 lines)
  LEGEND.md                 # Shared glossary and exit codes (<= 100 lines, leaf)
  craft/                    # On-demand topic playbooks (zero outbound links)
  map/
    specs/                  # Normative release/feature contracts (when specs = true)
    briefs/                 # Research briefs and synthesis tables (when briefs = true)
    adrs/                   # Append-only dated decisions
    rfcs/                   # Non-normative ideas (folder name is the sole status)
      threads/              # Quarantined free-form discussions (opt-in only)
      open/                 # Quarantined unapproved proposals
      promoted/             # Historical proposals promoted via a dated ADR (leaf)
      rejected/             # Declined proposals kept to avoid repeating (leaf)
  tracks/                   # Append-only debug + capability tracks (build, lab, deliver, survey)
  gear/                     # Repo-specific Python checks run by gear-checks
  camp/                     # Ephemeral gitignored runtime storage (logs/*.log, cache/*.json)
literature/                 # Created when literature = true (or goat/literature/ with --local)
  sources.bib               # Canonical BibTeX bibliography
  archive/                  # Gitignored original PDFs
  findings/                 # Distilled leaf notes (zero outbound links)
```

| Conversation Stage | Where the Trail Goes | Who Records It |
| :--- | :--- | :--- |
| Deep open discussion (no idea yet) | `goat/map/rfcs/threads/` | Opt-in only (never dump routine Q&A) |
| Unapproved or declined idea | `goat/map/rfcs/open/` (or `rejected/`) | Agent on deferral or decline |
| Chosen direction and rationale | `goat/map/adrs/YYYY-MM-DD-<slug>.md` (alternatives optional) | Agent on Gate 1 approval |
| Active contract | `goat/map/specs/` or `goat/map/briefs/` | Agent on Gate 1 approval |
| Execution and proof | `goat/tracks/<track>/<id>/{plan.md,runs/*.md}` | Machine receipt via `check --record <track>/<id>` |

<details>
<summary><strong>5-layer one-way Markdown DAG</strong> (enforced by <code>markdown-dag</code>)</summary>

<br />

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

</details>

## Pick Your Terrain

Start with the lean core backbone (`LAWS.md`, `TRAIL.md`, `LEGEND.md`, `adrs/`, `rfcs/`, `craft/`, `gear/`, `debug` track) and enable only the `[capabilities]` your project needs:

| Capability | What It Adds |
| :--- | :--- |
| **`specs`** *(default on)* | `goat/map/specs/` + `build` plan track for software delivery |
| **`briefs`** | `goat/map/briefs/` + `lab` and `deliver` tracks for experiments and deliverables |
| **`literature`** | `literature/{sources.bib,archive/,findings/}` + `survey` log track for papers |

<sub>Note: <code>briefs</code> and <code>literature</code> remain supported in <code>v0.9.0</code>, while dedicated scientific research workflows are evolving in sister project <a href="https://github.com/dieps13/goat-beyond-the-obvious">Goat Beyond the Obvious</a>.</sub>

```toml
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

At setup time, your agent asks for an init-time `--mode` (`cruise`, `guided`, `strict`) and `--reviewer` (`human`, `agent`, `both`) to render `LAWS.md`, `TRAIL.md`, and initial `[protected].files` without saving dead labels into `goat/config.toml`.

### Opt-In Packs (Craft & Gear)

Initialization scaffolds only `goat/craft/_template.md`. Copy extra rules only when the trail gets steep ([packs/README.md](https://github.com/dieps13/show-me-the-goat/blob/main/packs/README.md): `20` pure-ASCII playbooks + `9` stdlib checks):

- **Software (`specs`) starter:** `text-style.md`, `naming.md`, `debugging.md`, `commit.md`, `testing.md`, `review.md` plus `floor_guard.py` (and `no_local_paths.py` when hardcoding paths is a risk).
- **Research (`briefs`/`literature`) starter:** `text-style.md`, `env-and-config.md`, `citations.md`, `survey.md`, `data-hygiene.md`, `experiments.md` plus `bib_citekey_parity.py`, `archive_naming.py`, and `one_way_src_boundary.py`.

## Under the Hood

Agents and `action.yml` both invoke `python "<skill-dir>/scripts/baa.py"`. Example output from a clean check:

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

- **`baa init`:** scaffold `goat/`, optional `literature/`, and minimal `goat/config.toml` (`--with`, `--mode`, `--reviewer`, `--local`, `--dry-run`).
- **`baa status`:** read-only report of enabled `capabilities`, derived `goat/tracks/` states, git summary, and optional symbol map (`--all`, `--map`).
- **`baa check`:** run the 7 core checks plus `[commands]`, exiting `0` (pass), `1` (violation), or `2` (config/tool/safety error). Pass `--base <ref>` for PR merge-base diffs (`protected-files` and `gear-checks`), and `--record <track>` on full checks to write a verified receipt under `runs/` (default actor from `GOAT_ACTOR`, checking `Owns:` overlaps across concurrent tracks).

See [skills/goat-trail/references/commands.md](https://github.com/dieps13/show-me-the-goat/blob/main/skills/goat-trail/references/commands.md) for every flag, JSON output mode, and approval override (`GOAT_ALLOW_PROTECTED=1`, `GOAT_ALLOW_MAIN=1`).

<details>
<summary><strong>Developing Show Me The Goat itself</strong> (local setup and verification suite)</summary>

<br />

| Path | Purpose |
| :--- | :--- |
| `src/baa/` | Python `>= 3.11` stdlib-only engine (`core`, `assets`, `gates`, `cli`) |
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
It riffs on *"Talk is cheap. Show me the code."* When AI agents write code in seconds, what matters is the trail left behind: not the sports acronym, but the mountain goat that tests safe ledges and leaves a trail that proves the climb and guides whoever climbs next.

**Do I need to install a CLI or run commands manually?**
No. Install the plugin once and talk to your agent. The agent runs `skills/goat-trail/scripts/baa.py` automatically using Python `>= 3.11` stdlib only, and GitHub Actions CI runs `uses: dieps13/show-me-the-goat@v0.9.0`.

**Why is the internal launcher called `baa`?**
It is the sound a mountain goat makes when it spots a loose rock. Three letters, easy to read in logs and CI output.

**Can I try it without touching my team's repo root?**
Yes. Ask your agent for local mode (`--local`). Everything stays inside `goat/` (even `goat/literature/` when `literature` is enabled), and `goat/` is added to local `.git/info/exclude`.

**Why does Show Me The Goat refuse hand-written `Status: DONE` lines?**
Because stale checkboxes lie. `status` hashes the raw bytes of `plan.md` (`Plan-SHA`) and checks whether the recorded commit exists in git. If the plan moves underneath a run, the item immediately flips to `STALE`.

**Migrating from `goatmap`, earlier CLI, or `profile` setups?**
Show Me The Goat (formerly `goatmap`) evolved from a standalone CLI to Skills-First while keeping the exact same deterministic checks under `scripts/baa.py` and `action.yml`. Reinstall from `dieps13/show-me-the-goat`, remove legacy `profile`, `mode`, and `reviewer` keys from `goat/config.toml`, and declare `[capabilities]` (`specs`, `briefs`, `literature`) explicitly (see `CHANGELOG.md` for full steps).
