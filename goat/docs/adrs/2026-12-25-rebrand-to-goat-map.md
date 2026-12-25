# ADR: Rebrand Vibe to GoatMap (`goat-map` / `gmap` / `goat/`)

- **Status:** Accepted
- **Date:** 2026-12-25
- **Supersedes:** [v0.3 Minimal Init Standards, Operational Rules, and Opt-In Catalog](2026-12-24-v0-3-minimal-init-stds-and-catalog.md) (identity and naming only; architecture and runtime contracts remain unchanged)
- **Promoted-From:** [Optional Pre-PyPI Package and CLI Rebrand](../rfcs/promoted/2026-12-16-public-rebrand.md)

## Context

The previous identity (`vibe`, `vibe-harness`, `vibe/`) collided directly with Mistral AI's `mistral-vibe` CLI on `PATH`, `vibe` on PyPI, and `myshkin451/vibe-harness` on GitHub. Candidate replacements checked during pre-launch review also had collisions:

- `axis` collides with Netlify AXIS (`axis init`) and PyPI `axis`.
- `axs` collides with `AXS-Protocol/axs` (`axs` / `python -m axs`) and npm `axs`.
- `goat` collides with `goat-si/goat`, `ziuus/GOAT`, PyPI `goat`, and npm `goat`.
- `gm` collides with the built-in PowerShell alias `Get-Member` and GraphicsMagick on Unix `PATH`.

`goat-map` and `goatmap` are free on PyPI, npm, and `crates.io`, and `gmap` is free of PowerShell aliases and AI-agent CLI collisions while providing a memorable brand ("goat map" echoing "roadmap").

## Decision

1. Rebrand the repository, distribution, Python package, CLI binary, governance directory, managed fence, and protected-file override uniformly:
   - GitHub repository and PyPI distribution: `goat-map` (`https://github.com/dieps13/goat-map`)
   - CLI binary (`CLI_NAME`): `gmap` (`gmap init`, `gmap status`, `gmap check`)
   - Python import package: `src/goatmap/` (`goatmap`, `goatmap.core`, `goatmap.assets`, `goatmap.gates`, `goatmap.cli`)
   - Governance directory (`GOAT_DIR`): `goat/` (`goat/config.toml`, `goat/RULES.md`, `goat/PROCESS.md`, `goat/TERMS.md`, `goat/docs/`, `goat/works/`, `goat/tools/checks/`, `goat/tmp/`)
   - Managed router fence: `<!-- goatmap:start -->` / `<!-- goatmap:end -->`
   - Codebase map nonce fence: `<<<GOATMAP_MAP:{nonce}>>>` / `<<<END_GOATMAP_MAP:{nonce}>>>`
   - Protected-files override env var: `GOATMAP_ALLOW_PROTECTED=1`
   - Display name: `GoatMap`
2. Keep `__version__ = "0.3.1"`, zero runtime dependencies (`dependencies = []`), the 3-command CLI surface (`init`, `status`, `check`), and the 4 one-way `tach.toml` package boundaries unchanged.
3. Promote `2026-12-16-public-rebrand.md` from `goat/docs/rfcs/open/` to `goat/docs/rfcs/promoted/` and leave prior append-only ADRs (`2026-12-16` through `2026-12-24`) and promoted RFCs unchanged as historical records.

## Consequences

- `goat-map` removes direct `PATH`, PyPI, and GitHub name collisions with `mistral-vibe` and `vibe-harness`.
- Users adopting this release use `gmap` and `goat/`; existing repositories using `vibe/` must migrate paths, fences, and `GOATMAP_ALLOW_PROTECTED`.
- Historical ADRs and promoted RFCs keep their original `vibe` references for append-only auditability.
- A follow-up batch can add a thin plugin/`SKILL.md` wrapper and goat mascot assets without mixing features into this rebrand.
