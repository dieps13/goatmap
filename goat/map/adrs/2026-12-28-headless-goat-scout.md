# ADR: Headless Goat Scout Briefing and Terminal Impact Radar

- **Status:** Accepted
- **Date:** 2026-12-28
- **Supersedes:** [Goat Scout Prototype (v1)](2026-12-26-goat-scout-prototype.md) (HTML viewer scope only)

## Context

Prototype testing of `skills/goat-scout/viewer.html` (layered ledges, topographic relief, and gamified scrollytelling) showed that maintaining an animated browser UI pulls Goatmap away from its core identity as a lightweight, Markdown-first Context OS. That UI scope is recorded as rejected in `goat/map/rfcs/rejected/2026-12-28-goat-scout-interactive-html-ui.md`. Meanwhile, the zero-dependency static scan (`survey.json`), blast-radius/cycle analysis, pre-flight Markdown reporting, and `baa init` blueprint remain highly useful for both brownfield onboarding and daily refactoring.

## Decision

1. Remove `skills/goat-scout/viewer.html` and the `--render`, `--tour`, and `--open` flags (along with `webbrowser`, `build_default_tour()`, `validate_tour()`, and `render_html()`); keep `skills/goat-scout/` at two zero-dependency files: `SKILL.md` and `scout.py` (Python `>= 3.11` stdlib only).
2. Keep `survey.json` at `schemaVersion: 1` and emit a concise companion `brief.md` (`<= 120` lines, pure ASCII, LF, optional `--stdout`) written by default to the OS temporary directory (never into `goat/camp/` or the scanned repository).
3. Add daily terminal refactoring queries to `scout.py` (both supporting `--survey <survey.json>`):
   - `--impact <module-or-file>`: resolve node ID, module name, or POSIX/Windows file path, print metrics, risks, direct (`+1`) and transitive (`+2`) dependents, outgoing imports, and explicitly labeled heuristic `tested_by` links; exit `1` on unknown or ambiguous target.
   - `--diff`: print 1-hop working-tree `diffRisk`, changed/affected modules, layers, risk flags, and heuristic test targets.
4. Keep `src/goatmap/` core CLI commands (`baa init`, `baa status`, `baa check`), `goat/config.toml` schema, and strict `markdown-dag` unchanged.

## Consequences

- `skills/goat-scout/` sheds ~59 KB of frontend code and becomes directly readable by both humans and coding agents in terminals and editors.
- Brownfield setup and daily refactoring share one zero-token stdlib tool (`scout.py`) with strict exit codes (`0` pass, `1` unknown impact target, `2` invalid path, safety error, or malformed JSON).
- Removing `--render` / `--tour` / `--open` is a breaking change limited to the internal `scout.py` helper script; `baa` CLI and `survey.json` `schemaVersion: 1` remain backwards-compatible.
