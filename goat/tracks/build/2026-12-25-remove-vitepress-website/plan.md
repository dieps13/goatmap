# Build Plan: Remove VitePress Website

- **Release Spec:** [v0.4 Release Spec](../../../map/specs/releases/v0-4.md)
- **Standards:** [testing.md](../../../craft/testing.md), [commit.md](../../../craft/commit.md)

## Goal

Remove the unhosted VitePress `website/` directory from the main repository so the core repo stays focused on Python, Markdown governance, and skills, while relocating the mascot and logo assets to `assets/`.

## Affected Paths

- `assets/mascot.jpg` and `assets/logo.svg` (moved from `website/public/`)
- `website/` (deleted, including untracked `node_modules/` and `.vitepress/`)
- `README.md`
- `.github/workflows/ci.yml`
- `.gitignore`
- `goat/gear/03_cli_docs_and_hooks.py`
- `tests/unit/test_repo_checks.py`
- `goat/craft/text-style.md`

## Kept Intact

- `catalog/checks/no_emoji_ascii.py` and `tests/unit/test_catalog_checks.py` (reusable check for downstream repos with `website/vi/`)
- `CHANGELOG.md` and `goat/map/adrs/*.md` (append-only historical records)

## Verification

- Confirm `assets/mascot.jpg` and `assets/logo.svg` exist and `website/` does not exist.
- `.venv\Scripts\ruff.exe check .`, `.venv\Scripts\pyright.exe`, `.venv\Scripts\tach.exe check`, `.venv\Scripts\pytest.exe -q`, `.venv\Scripts\gmap.exe status`, and `.venv\Scripts\gmap.exe check` exit `0`.
