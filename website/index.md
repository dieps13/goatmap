---
layout: home

hero:
  name: Vibe
  text: Composable Context OS + 3-Command Enforcer
  tagline: Govern AI coding and research agents with prod/lab profiles, cruise/guided/strict modes, pluggable reviewers, and deterministic checks via init, status, and check. Zero runtime dependencies.
  image:
    src: /logo.svg
    alt: Vibe Logo
  actions:
    - theme: brand
      text: Get Started
      link: /guide/quickstart
    - theme: alt
      text: CLI Reference
      link: /reference/cli
    - theme: alt
      text: View on GitHub
      link: https://github.com/dieps13/vibe

features:
  - icon:
      src: /icons/context.svg
      alt: Two Domain Profiles
    title: prod & lab Profiles
    details: Use prod for shipping software (specs, build, debug) or lab for research and R&D (briefs, refs surveys/papers/sources.bib, gitignored pdfs, survey/lab/deliver).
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
    details: Enforce allowed links, leaf docs, quarantined rfcs/open/, zero inbound links into vibe/works/, DFS cycle detection, and lab PDF link bans.
    link: /guide/concepts
  - icon:
      src: /icons/memory.svg
      alt: Whitelisted vibe/tmp/
    title: Whitelisted vibe/tmp/
    details: Restrict CLI-owned ephemeral space to logs/*.log and cache/*.json, flag foreign files immediately, and prune expired entries by TTL.
    link: /reference/gates
  - icon:
      src: /icons/gates.svg
      alt: 3-Command CLI and 5 Core Checks
    title: 3-Command CLI & 5 Core Checks
    details: Enforce markdown-dag, tmp-guard, safety, protected-files, and tools-checks alongside your own [commands] via strict 0, 1, and 2 exit codes.
    link: /reference/cli
  - icon:
      src: /icons/zero-deps.svg
      alt: Zero Dependencies and Config-Driven Tracks
    title: Zero Dependencies & Verified Lab Outcomes
    details: Pure Python >= 3.11 stdlib-only core with append-only work tracks and lab outcomes (confirmed, disproved, inconclusive) that preserve dead ends.
    link: /recipes/
---

<div class="vibe-showcase">

<div class="vibe-metrics">
  <div class="vibe-metric">
    <strong>2 x 3</strong>
    <span>Profiles &amp; control modes</span>
  </div>
  <div class="vibe-metric">
    <strong>3</strong>
    <span>CLI commands</span>
  </div>
  <div class="vibe-metric">
    <strong>5</strong>
    <span>Core checks</span>
  </div>
  <div class="vibe-metric">
    <strong>0 / 1 / 2</strong>
    <span>Exit codes</span>
  </div>
</div>

## Attach in 60 Seconds

<div class="vibe-grid">
  <div class="vibe-card">
    <span class="vibe-step-badge">STEP 01</span>
    <h3>Install from GitHub</h3>
    <p>Install editable into Python &gt;= 3.11 with zero third-party runtime packages.</p>
  </div>
  <div class="vibe-card">
    <span class="vibe-step-badge">STEP 02</span>
    <h3>Pick Profile &amp; Mode</h3>
    <p>Run <code>vibe init</code> for <code>prod</code>/<code>guided</code> or <code>vibe init --profile lab --mode guided</code> for research and R&amp;D.</p>
  </div>
  <div class="vibe-card">
    <span class="vibe-step-badge">STEP 03</span>
    <h3>Inspect &amp; Enforce</h3>
    <p>Wire native tools under <code>[commands]</code> in <code>vibe/config.toml</code> and run <code>vibe check</code>.</p>
  </div>
</div>

```powershell
# 1. Clone and install editable
git clone https://github.com/dieps13/vibe.git
python -m pip install -e ./vibe

# 2. Initialize inside a target Git repository (prod default, or lab research)
cd path/to/your-repo
vibe init
vibe init --profile lab --mode guided --reviewer both

# 3. Inspect state and enforce checks
vibe status
vibe status --map
vibe check --fast
vibe check
```

## 2-Axis Composable Model

```text
Axis 1 - Domain Profile (what layout & DAG you use):
  prod (default) : specs/{releases,features}, works/{build,debug}
  lab            : docs/{briefs,stds,adrs,rfcs}/, refs/{surveys,papers,sources.bib,pdfs/},
                   works/{survey,lab,deliver}

Axis 2 - Control Policy (how tightly agents are overseen):
  mode     : cruise (safety floor, human-approved commit) | guided (2-Gate) | strict (expanded locks)
  reviewer : human | agent (fresh-context verifier) | both (agent first, human approves)
```

## Without Vibe vs With Vibe

| Concern | Without Vibe | With Vibe |
| :--- | :--- | :--- |
| Agent context | Giant stale prompt files that drift and overflow | Budgeted `AGENTS.md` fence and composable `vibe/` Markdown Context OS |
| Project archetypes | Same delivery layout forced onto research and R&D | Crisp `prod` vs `lab` profiles with `sources.bib` and gitignored PDFs |
| Oversight flexibility | One fixed workflow rewritten manually per repo | Orthogonal `mode` and `reviewer` flags rendered from reusable snippets |
| Parallel progress | Hand-edited status files causing merge conflicts | Append-only `vibe/works/` with derived state and `lab` outcomes |
| Verification | Ad-hoc scripts or silently skipped checks | 3-command CLI and 5 core checks with strict `0` / `1` / `2` exit codes |

## Next Steps

- Follow the [Quickstart](./guide/quickstart.md) to install Vibe and pick your profile and mode.
- Read [Core Concepts](./guide/concepts.md) for the 2-axis model, `prod`/`lab` DAG maps, and append-only `vibe/works/`.
- Check the [CLI Reference](./reference/cli.md), [Config & Checks](./reference/gates.md), and [Language & Custom Check Recipes](./recipes/index.md).

</div>
