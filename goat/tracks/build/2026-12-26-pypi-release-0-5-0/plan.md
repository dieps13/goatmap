# Build Plan: PyPI Release 0.5.0

- **Specs:** [cli-contract.md](../../../map/specs/features/core/cli-contract.md)
- **Standards:** [commit.md](../../../craft/commit.md)

## Goal

Prepare `goatmap` `0.5.0` for PyPI publication via GitHub Actions Trusted Publishing (OIDC) with synchronized version metadata, PyPI-safe `README.md` links, and verified wheel/sdist artifacts.

## Scope

- Add `.github/workflows/publish.yml` triggered on published GitHub releases (`v<version>` matching `pyproject.toml`).
- Bump active version strings from `0.4.1` to `0.5.0` across `pyproject.toml`, `src/goatmap/core/models.py`, plugin manifests, skill metadata, `cli-contract.md`, and `tests/e2e/test_v2_workflow.py`.
- Update `README.md` image and file links to absolute GitHub URLs and switch install command to `pip install goatmap`.
- Add `[0.5.0]` entry to `CHANGELOG.md` and keep historical tracks and earlier changelog sections untouched.

## Acceptance Criteria

- `.github/workflows/publish.yml` validates tag/version match, runs full checks, builds sdist and wheel, runs `twine check --strict`, smoke-tests the wheel in a clean virtualenv, and publishes via OIDC (`id-token: write`).
- `python -m build`, `twine check --strict`, wheel template inspection, and clean-venv `baa --version` / `baa init --dry-run` pass outside the repository tree.
- `ruff`, `pyright`, `tach`, `pytest`, `baa status`, and all non-protected `baa check --only <id>` gates exit `0`; `protected-files` flags only `pyproject.toml` until Gate 2 approval.
