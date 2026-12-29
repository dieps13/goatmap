# ADR: Composable Capabilities (`[capabilities]`) and `rnd` Preset

- **Status:** Accepted
- **Date:** 2026-12-29
- **Supersedes:** [v0.3 Profiles and Control Modes](2026-12-24-v0-3-profiles-and-control-modes.md) (profile-coupled DAG and fixed track defaults), [Mountain Goat Layout and Root Literature Archive](2026-12-25-mountain-goat-layout-and-literature.md) (drops default `literature/surveys/` scaffold)
- **Related:** [Rename Log-Track `notes/` to `steps/`](2026-12-29-rename-log-track-steps.md)

## Context

Dogfooding Goatmap on a robotics R&D repository (`recon`) exposed friction caused by coupling domain layout, tracks, DAG rules, and templates to a binary `profile` switch (`prod` vs `lab`). Hybrid projects (research briefs, literature archives, experiments, and eventually promoted production specs) had to pick `lab` and manually edit rules, tracks, DAG assumptions, and pack checks.

Additionally, `literature/surveys/` overlapped with `goat/tracks/survey/` and synthesis tables inside `goat/map/briefs/`, `Depends-On:` could not wait on `log_tracks` (`survey` or `debug`), and `baa init` did not warn when appending to an oversized `AGENTS.md` or initializing outside git.

## Decision

1. **Add orthogonal `[capabilities]` (`specs`, `briefs`, `literature`) in `goat/config.toml` (`version = 2`):**
   - `specs`: enables `goat/map/specs/` and default `build` plan track.
   - `briefs`: enables `goat/map/briefs/` and default `lab`, `deliver` tracks.
   - `literature`: enables `literature/{sources.bib,archive/,findings/}` and default `survey` log track.
   - `debug` log track is enabled by default for every configuration.
2. **Keep `profile` as a beginner preset (backwards-compatible):**
   - `prod` (default): `specs=true, briefs=false, literature=false`.
   - `lab`: `specs=false, briefs=true, literature=true`.
   - `rnd` (new): `specs=true, briefs=true, literature=true`.
   - Add `baa init --with <caps>` (comma-separated `specs,briefs,literature`) to override preset capabilities cleanly without priority ambiguity.
3. **Replace split DAG tables with one unified capability-gated Markdown DAG:**
   - Enable `SPEC_RELEASE`/`SPEC_FEATURE`, `BRIEF`, and `LIT_SURVEY`/`LIT_FINDING` classification and hygiene rules independently per capability so hybrid repos can mix `specs/`, `briefs/`, and `literature/` simultaneously (allowing `BRIEF -> SPEC_FEATURE` and `TRACKS -> SPEC_*|BRIEF|ADR|LIT_*|CRAFT`).
   - Always forbid inbound links into `literature/archive/` regardless of capability flags.
4. **Support cross-track `Depends-On:` from `plan_tracks` to `log_tracks`:**
   - Evaluate `log_tracks` first so plan items (for example `lab` experiments) can declare `Depends-On: survey/<id>` (or bare `<id>` when unique) and derive `BLOCKED` until the log item reaches `DONE`.
5. **Drop `literature/surveys/` from default `lab`/`rnd` scaffolding** and keep `goat/tracks/survey/` (`topic.md` + `steps/*.md`) paired with synthesis tables inside `goat/map/briefs/`.
6. **Upgrade init UX and packs:**
   - Warn with `agents-budget-exceeded` when `baa init` appends a fenced block to an existing `AGENTS.md` exceeding 80 lines, and note in non-git hook skip output that `baa check` requires git.
   - Upgrade `packs/checks/archive_naming.py` for `[topic/]YYYY_FirstAuthor_ShortTitle.pdf`, add `experiments`/`labs` to `packs/checks/one_way_src_boundary.py`, and add `packs/checks/no_emoji.py` (blocks emojis/decorative icons while permitting localized UTF-8 text and math symbols).

## Consequences

- Existing `version = 2` repos using only `profile = "prod"` or `profile = "lab"` remain valid with zero breaking changes (aside from `lab` now also including `debug` in default `log_tracks`).
- Hybrid robotics and applied AI repos adopt `--profile rnd` or `--with briefs,literature` and evolve by flipping `specs = true` when code matures.
- One unified DAG removes duplication between `prod` and `lab` edge maps.
