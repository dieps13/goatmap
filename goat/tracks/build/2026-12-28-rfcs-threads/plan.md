# Build Plan: Quarantined Brainstorm Threads (`goat/map/rfcs/threads/`)

- **Date:** 2026-12-28
- **Spec:** [markdown-dag.md](../../../map/specs/features/core/markdown-dag.md), [init-scaffold.md](../../../map/specs/features/core/init-scaffold.md)
- **ADR:** [2026-12-28-rfcs-threads-quarantined-brainstorm.md](../../../map/adrs/2026-12-28-rfcs-threads-quarantined-brainstorm.md)
- **Standards:** [testing.md](../../../craft/testing.md)
- **Depends-On:** none

## Scope

1. Branch `feat/rfcs-threads` from `main` (`b27516f`), create `goat/map/rfcs/threads/.gitkeep`, add ADR, update `markdown-dag.md` and `init-scaffold.md`, and open this track plan.
2. Add `RFC_THREAD` quarantine rules to `src/goatmap/gates/markdown_dag.py` and scaffold `goat/map/rfcs/threads` in `src/goatmap/assets/__init__.py` (`INIT_EMPTY_DIRS` and `_LAB_SHARED_EMPTY_DIRS`).
3. Update `LAWS.md.tmpl`, `lab_LAWS.md.tmpl`, `LEGEND.md.tmpl`, `lab_LEGEND.md.tmpl`, approved protected `goat/LAWS.md`, `goat/LEGEND.md`, and `README.md`.
4. Add unit tests in `tests/unit/test_markdown_dag.py` and `tests/unit/test_assets.py`.
5. Run all repository checks green, record run file, and stop at Gate 2 without committing, pushing, or merging.

## Verification

- `.venv\Scripts\ruff.exe check .`
- `.venv\Scripts\pyright.exe`
- `.venv\Scripts\tach.exe check`
- `.venv\Scripts\pytest.exe -q`
- `.venv\Scripts\baa.exe status --all`
- `.venv\Scripts\baa.exe check --allow-protected`
