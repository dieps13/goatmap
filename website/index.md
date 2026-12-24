---
layout: home

hero:
  name: Vibe
  text: Markdown Context OS + 3-Command Enforcer
  tagline: Govern AI coding agents with structured Markdown under vibe/ and deterministic checks via init, status, and check. Zero runtime dependencies.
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
      alt: Markdown Context OS
    title: Markdown Context OS in vibe/
    details: Keep static rules, process, terms, standards, specs, ADRs, and RFCs in one budgeted layout with managed AGENTS.md fences.
    link: /guide/concepts
  - icon:
      src: /icons/converge.svg
      alt: 5-Layer One-Way Markdown DAG
    title: 5-Layer One-Way Markdown DAG
    details: Enforce allowed edges, leaf docs, quarantined rfcs/open/, zero inbound links into vibe/works/, DFS cycle detection, and same-day acyclic ADRs.
    link: /guide/concepts
  - icon:
      src: /icons/swarm.svg
      alt: Append-Only vibe/works/
    title: Append-Only 0-Conflict vibe/works/
    details: Track build plans and debug issues with append-only runs and notes so parallel devs and agents derive status with zero merge conflicts.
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
      alt: Zero Dependencies and 2-Gate Autonomy
    title: Zero Dependencies & 2-Gate Batch Autonomy
    details: Pure Python >= 3.11 stdlib-only core paired with Gate 1 upfront batch alignment, autonomous parallel waves, and Gate 2 final review.
    link: /recipes/
---

<div class="vibe-showcase">

<div class="vibe-metrics">
  <div class="vibe-metric">
    <strong>0</strong>
    <span>Runtime dependencies</span>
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
    <h3>Scaffold vibe/</h3>
    <p>Run <code>vibe init</code> for full setup or <code>vibe init --local</code> to stay inside <code>vibe/</code> only.</p>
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

# 2. Initialize inside a target Git repository
cd path/to/your-repo
vibe init

# 3. Inspect state and enforce checks
vibe status
vibe status --map
vibe check --fast
vibe check
```

## Harness Flow

```text
Session Start:
  README.md -> AGENTS.md (static router, <= 80 lines)
            -> vibe/RULES.md (hard laws, <= 100 lines)
            -> vibe/PROCESS.md (2-gate workflow, <= 120 lines)
            -> vibe/TERMS.md (vocabulary leaf, <= 100 lines)
            -> vibe/docs/{stds,specs,adrs}/ (on demand)
            -x vibe/docs/rfcs/open/, vibe/works/, vibe/tmp/ (do not preload)

2-Gate Batch Loop:
  Gate 1 (Batch Alignment) -> Autonomous Parallel Waves (vibe/works/ append-only)
                           -> vibe check --fast (.githooks/pre-commit)
                           -> vibe check (5 core checks + [commands])
                           -> Gate 2 (Final Review & Commit Approval)
```

## Without Vibe vs With Vibe

| Concern | Without Vibe | With Vibe |
| :--- | :--- | :--- |
| Agent context | Giant stale prompt files that drift and overflow | Budgeted `AGENTS.md` fence and `vibe/` Markdown Context OS |
| Doc architecture | Tangled links, cycles, and unreviewed RFCs treated as truth | 5-layer one-way Markdown DAG with quarantined `rfcs/open/` |
| Parallel progress | Hand-edited status files causing merge conflicts | Append-only `vibe/works/` with derived state in `vibe status` |
| Temp scratch space | Important notes lost in ad-hoc ignored folders | Whitelisted `vibe/tmp/` (`logs/*.log`, `cache/*.json`) with TTL guard |
| Verification | Ad-hoc scripts or silently skipped checks | 3-command CLI and 5 core checks with strict `0` / `1` / `2` exit codes |

## Next Steps

- Follow the [Quickstart](./guide/quickstart.md) to install Vibe and configure `vibe/config.toml`.
- Read [Core Concepts](./guide/concepts.md) for the 5-layer DAG, append-only `vibe/works/`, and 2-gate batch autonomy.
- Check the [CLI Reference](./reference/cli.md), [Config & Checks](./reference/gates.md), and [Language & Custom Check Recipes](./recipes/index.md).

</div>
