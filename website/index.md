---
layout: home

hero:
  name: GoatMap
  text: Composable Context OS + 3-Command Enforcer
  tagline: Mountain goats cross steep cliffs without slipping and leave a trail behind. GoatMap does the same for AI coding and research agents with prod/lab profiles, cruise/guided/strict modes, and init/status/check. Zero runtime dependencies.
  image:
    src: /mascot.jpg
    alt: GoatMap Mascot
  actions:
    - theme: brand
      text: Get Started
      link: /guide/quickstart
    - theme: alt
      text: CLI Reference
      link: /reference/cli
    - theme: alt
      text: View on GitHub
      link: https://github.com/dieps13/goat-map

features:
  - icon:
      src: /icons/context.svg
      alt: Two Domain Profiles
    title: prod & lab Profiles
    details: Use prod for shipping software (specs, build, debug) or lab for research and R&D (briefs, literature/{surveys,findings,sources.bib,archive/}, survey/lab/deliver).
    link: /guide/concepts
  - icon:
      src: /icons/swarm.svg
      alt: Orthogonal Mode and Reviewer Axes
    title: Orthogonal mode & reviewer Axes
    details: Tune oversight with cruise, guided, or strict modes and human, agent, or both reviewers on any profile without rewriting governance docs.
    link: /guide/concepts
  - icon:
      src: /icons/converge.svg
      alt: Profile-Driven Markdown DAG
    title: Profile-Driven One-Way Markdown DAG
    details: Enforce allowed links, leaf docs, quarantined rfcs/open/, zero inbound links into goat/tracks/, DFS cycle detection, and lab PDF link bans.
    link: /guide/concepts
  - icon:
      src: /icons/memory.svg
      alt: Whitelisted goat/camp/
    title: Whitelisted goat/camp/
    details: Restrict CLI-owned ephemeral space to logs/*.log and cache/*.json, flag foreign files immediately, and prune expired entries by TTL.
    link: /reference/gates
  - icon:
      src: /icons/gates.svg
      alt: 3-Command CLI and 5 Core Checks
    title: 3-Command CLI & 5 Core Checks
    details: Enforce markdown-dag, camp-guard, safety, protected-files, and gear-checks alongside your own [commands] via strict 0, 1, and 2 exit codes.
    link: /reference/cli
  - icon:
      src: /icons/zero-deps.svg
      alt: Zero Dependencies and Config-Driven Tracks
    title: Zero Dependencies & Verified Lab Outcomes
    details: Pure Python >= 3.11 stdlib-only core with append-only work tracks and lab outcomes (confirmed, disproved, inconclusive) that preserve dead ends.
    link: /recipes/
---

<div class="gmap-showcase">

<div class="gmap-metrics">
  <div class="gmap-metric">
    <strong>2 x 3</strong>
    <span>Profiles &amp; control modes</span>
  </div>
  <div class="gmap-metric">
    <strong>3</strong>
    <span>CLI commands</span>
  </div>
  <div class="gmap-metric">
    <strong>5</strong>
    <span>Core checks</span>
  </div>
  <div class="gmap-metric">
    <strong>0 / 1 / 2</strong>
    <span>Exit codes</span>
  </div>
</div>

## Attach in 60 Seconds

<div class="gmap-grid">
  <div class="gmap-card">
    <span class="gmap-step-badge">STEP 01</span>
    <h3>Install from GitHub</h3>
    <p>Install editable into Python &gt;= 3.11 with zero third-party runtime packages.</p>
  </div>
  <div class="gmap-card">
    <span class="gmap-step-badge">STEP 02</span>
    <h3>Pick Profile &amp; Mode</h3>
    <p>Run <code>gmap init</code> for <code>prod</code>/<code>guided</code> or <code>gmap init --profile lab --mode guided</code> for research and R&amp;D.</p>
  </div>
  <div class="gmap-card">
    <span class="gmap-step-badge">STEP 03</span>
    <h3>Inspect &amp; Enforce</h3>
    <p>Wire native tools under <code>[commands]</code> in <code>goat/config.toml</code> and run <code>gmap check</code>.</p>
  </div>
</div>

```powershell
# 1. Clone and install editable
git clone https://github.com/dieps13/goat-map.git
python -m pip install -e ./goat-map

# 2. Initialize inside a target Git repository (prod default, or lab research)
cd path/to/your-repo
gmap init
gmap init --profile lab --mode guided --reviewer both

# 3. Inspect state and enforce checks
gmap status
gmap status --map
gmap check --fast
gmap check
```

## 2-Axis Composable Model

```text
Axis 1 - Domain Profile (what layout & DAG you use):
  prod (default) : goat/map/specs/{releases,features}, goat/craft/, goat/tracks/{build,debug}
  lab            : goat/map/{briefs,adrs,rfcs}/, goat/craft/, literature/{surveys,findings,sources.bib,archive/},
                   goat/tracks/{survey,lab,deliver}

Axis 2 - Control Policy (how tightly agents are overseen):
  mode     : cruise (safety floor, human-approved commit) | guided (2-Gate) | strict (expanded locks)
  reviewer : human | agent (fresh-context verifier) | both (agent first, human approves)
```

## Without GoatMap vs With GoatMap

| Concern | Without GoatMap | With GoatMap |
| :--- | :--- | :--- |
| Agent context | Giant stale prompt files that drift and overflow | Budgeted `AGENTS.md` fence and composable `goat/` Markdown Context OS |
| Project archetypes | Same delivery layout forced onto research and R&D | Crisp `prod` vs `lab` profiles with `sources.bib` and gitignored PDFs |
| Oversight flexibility | One fixed workflow rewritten manually per repo | Orthogonal `mode` and `reviewer` flags rendered from reusable snippets |
| Parallel progress | Hand-edited status files causing merge conflicts | Append-only `goat/tracks/` with derived state and `lab` outcomes |
| Verification | Ad-hoc scripts or silently skipped checks | 3-command CLI and 5 core checks with strict `0` / `1` / `2` exit codes |

## Next Steps

- Follow the [Quickstart](./guide/quickstart.md) to install GoatMap and pick your profile and mode.
- Read [Core Concepts](./guide/concepts.md) for the 2-axis model, `prod`/`lab` DAG maps, and append-only `goat/tracks/`.
- Check the [CLI Reference](./reference/cli.md), [Config & Checks](./reference/gates.md), and [Language & Custom Check Recipes](./recipes/index.md).

</div>
