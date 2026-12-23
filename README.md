# Vibe

Deterministic, context-first agent harness CLI: attaches cleanly to any repository to manage context routing, file/git guardrails, and language-agnostic verification commands.

> Status: `v0.3` private development release (Slices 1-5 implemented; package version `0.1.0` until release tag bump). `vibe` is the private CLI/repo name; `CLI_NAME` is centralized so public packaging can be finalized before open-sourcing.

## Quickstart

Install editable from a local clone into your Python `>= 3.11` environment:

```powershell
python -m pip install -e "<repo-path>"
```

Attach Vibe to a target Git repository:

```powershell
vibe init --install-hooks
# Optional: also scaffold RULES.md, docs/rules/swarm.md, and docs/{decisions,specs,rfcs}/
vibe init --with-docs --install-hooks
# Optional: also scaffold .githooks/commit-msg for Conventional Commits
vibe init --with-commit-hook --install-hooks
# Optional: zero-tracked-file brownfield attach inside .vibe/ only
vibe init --local
```

Declare your repository's own fast and full verification commands under `[commands]` in `vibe.toml` (Vibe has no language-specific plugins):

```toml
[commands]
fast = [
  { id = "ruff", cmd = ["ruff", "check", "."] },
  { id = "tach", cmd = ["tach", "check"] },
]
full = [
  { id = "pyright", cmd = ["pyright"] },
  { id = "pytest", cmd = ["pytest", "-q"] },
]
```

Run checks and diagnostics:

```powershell
vibe check --stage fast
vibe check --stage full
vibe check --gate commit-check --commit-msg-file .git/COMMIT_EDITMSG
vibe check --gate shortcut-debt
vibe check --gate spec-freshness
vibe check --stage full --record .vibe/work/build/v0-1-1/my-slice
vibe check --stage fast --record .vibe/work/debug/2026-12-23-my-bug --expect-fail
vibe doctor
# Inspect build/, debug/ findings.tsv, legacy items, and DAG dependencies
vibe doctor --work
vibe doctor --work --mermaid
# Print a compact, nonce-fenced repository symbol map
vibe map
```

Use `--json` and `--non-interactive` for machine-readable CI/agent output. Exit codes are strict: `0` pass, `1` blocking violation, `2` tool, config, or invocation error.

## Core Design

- **Context-first & agent-agnostic:** Works with any coding agent via `AGENTS.md` (managed fence with embedded Harness Flow), shell CLI (`vibe init`, `vibe check`, `vibe doctor`, `vibe map`), and Git hooks/CI.
- **Plug-in & adapt:** Default `vibe init` scaffolds only Vibe's own footprint (`.vibe/`, `vibe.toml`, managed `AGENTS.md` block, `.githooks/pre-commit`); optional `--with-docs` scaffolds starter `RULES.md`, `docs/rules/swarm.md`, and `docs/{decisions,specs,rfcs}/`, and `[paths]` adapts `doc-check` to existing layouts.
- **Language-agnostic:** No stack plugins in Vibe; language intelligence stays with Skills, LSP, and MCP while any repo declares its own fast/full checks under `[commands]` in `vibe.toml`.
- **Zero runtime dependencies in core:** Pure Python `>= 3.11` stdlib.

## Local Development Setup

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"
.venv\Scripts\ruff.exe check .
.venv\Scripts\pyright.exe
.venv\Scripts\tach.exe check
.venv\Scripts\pytest.exe -q
```

## Governance

- Agent instructions: [AGENTS.md](AGENTS.md)
- Mandatory rules: [RULES.md](RULES.md)
- Framework terminology: [TERMS.md](TERMS.md)
- Architecture decisions: [2026-12-16 Initial ADR](docs/decisions/2026-12-16-v0-1-architecture-and-boundaries.md), [2026-12-20 Context-First Adapter ADR](docs/decisions/2026-12-20-context-first-adapter-architecture.md), [2026-12-22 Verified Evidence & Work Tracks ADR](docs/decisions/2026-12-22-verified-evidence-and-work-tracks.md), [2026-12-23 Multi-Slice DAG, Local Attach, and Map ADR](docs/decisions/2026-12-23-v0-2-dag-local-attach-and-map.md), [2026-12-23 Quality Gates, Ratchets, and Init Hygiene ADR](docs/decisions/2026-12-23-v0-3-quality-gates-ratchets-and-init-hygiene.md)
- Active release spec: [docs/specs/releases/v0-3.md](docs/specs/releases/v0-3.md)
- Working rules: [commit.md](docs/rules/commit.md), [decisions.md](docs/rules/decisions.md), [swarm.md](docs/rules/swarm.md), [text-style.md](docs/rules/text-style.md)
