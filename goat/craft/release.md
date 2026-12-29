# Standard: Releases and Versioning

## When to Use

Apply whenever cutting a version bump, preparing a release tag, or publishing a GitHub Release.

## Standard

- Keep ongoing changes under `## [Unreleased]` in `CHANGELOG.md`; never bump the package version automatically during routine feature, docs, or fix batches.
- GitHub tags (`vX.Y.Z`) and GitHub Releases are the single source of truth for distribution (plugin installs and `action.yml`); PyPI publishing is retired.
- While in `0.x`: increment `patch` (`0.x.Y`) for bug fixes, docs, and non-breaking skill or pack additions; increment `minor` (`0.X.0`) only for a completed major milestone or breaking CLI/layout change.
- Obtain explicit human approval before editing protected `pyproject.toml` (`--allow-protected` or `GOAT_ALLOW_PROTECTED=1`).
- Update every versioned surface in the same release commit: `pyproject.toml`, `src/goatmap/core/models.py` (`__version__`), `.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json` (if versioned), `.codex-plugin/plugin.json`, `.cursor-plugin/plugin.json`, `gemini-extension.json`, `skills/goat-trail/SKILL.md`, `skills/goat-scout/SKILL.md`, `skills/goat-trail/references/commands.md`, `goat/map/specs/features/core/cli-contract.md`, `tests/e2e/test_v2_workflow.py`, and `CHANGELOG.md`.
- Never create git tags or publish a GitHub Release without explicit Gate 2 approval.
- Leave this file with zero outbound Markdown links; reference paths in inline backticks.

## Verification

- Run `.venv\Scripts\ruff.exe check .`, `.venv\Scripts\pyright.exe`, `.venv\Scripts\tach.exe check`, `.venv\Scripts\pytest.exe -q` (enforces manifest and skill version sync), `.venv\Scripts\baa.exe status`, and `.venv\Scripts\baa.exe check`.
- Confirm `baa --version`, `pyproject.toml`, `CHANGELOG.md`, and the planned `vX.Y.Z` tag all match before publishing.
