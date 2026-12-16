# Vibe Documentation

Documentation is organized into three layers with distinct lifecycles:

| Directory | Purpose | Naming & Rules |
| :--- | :--- | :--- |
| `decisions/` | Append-only ADRs recording **why** key architectural choices were made | `YYYY-MM-DD-<slug>.md` (copy [_template.md](decisions/_template.md)) |
| `specs/` | Normative contracts: frozen `releases/` (active: [v0.1](specs/releases/v0-1.md)) and evergreen `features/` (`core/`, `gates/`, `plugins/`) | `vX-Y.md` / `<feature>.md` (`_release_template.md`, `_feature_template.md`) |
| `rfcs/` | Non-normative ideas ([rfcs/README.md](rfcs/README.md)); never preloaded at session start | `YYYY-MM-DD-<slug>.md` inside `open/`, `parked/`, `promoted/`, `rejected/` |

## Conventions

- Do **not** maintain manual file indexes here (prevents merge conflicts across parallel contributors and agents).
- Files prefixed with `_` are templates skipped by `doc-check`.
- Repository rules and workflow: [AGENTS.md](../AGENTS.md) and [RULES.md](../RULES.md).
