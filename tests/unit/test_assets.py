"""Unit tests for packaged initialization templates and directory layout."""

from pathlib import Path

import pytest

from vibe.assets import (
    CORE_INIT_TEMPLATES,
    DOCS_EMPTY_DIRS,
    DOCS_INIT_TEMPLATES,
    INIT_EMPTY_DIRS,
    INIT_TEMPLATES,
    load_template,
)
from vibe.core import (
    DEFAULT_ENABLED_GATES,
    DEFAULT_PROTECTED_CONFIGS,
    DEFAULT_ROUTERS,
    FENCE_END,
    FENCE_START,
    load_config,
)


def test_init_templates_and_empty_dirs_contract() -> None:
    expected_dirs = (
        "docs/specs/releases",
        "docs/specs/features",
        "docs/rfcs/open",
        "docs/rfcs/promoted",
        "docs/rfcs/rejected",
    )
    assert DOCS_EMPTY_DIRS == expected_dirs
    assert INIT_EMPTY_DIRS == expected_dirs
    assert len(CORE_INIT_TEMPLATES) == 4
    assert len(DOCS_INIT_TEMPLATES) == 7
    assert len(INIT_TEMPLATES) == 11
    assert "docs/rules/swarm.md" in {spec.rel_path for spec in DOCS_INIT_TEMPLATES}
    assert "docs/README.md" not in {spec.rel_path for spec in INIT_TEMPLATES}
    assert {spec.rel_path for spec in CORE_INIT_TEMPLATES} == {
        "AGENTS.md",
        "vibe.toml",
        ".vibe/.gitignore",
        ".githooks/pre-commit",
    }

    for spec in INIT_TEMPLATES:
        content = load_template(spec.template_name)
        assert content.strip() != ""
        assert "\r" not in content


def test_agents_template_omits_managed_fence_markers() -> None:
    content = load_template("AGENTS.md.tmpl")
    assert FENCE_START not in content
    assert FENCE_END not in content
    assert "## Harness Flow" in content
    assert "(RULES.md)" not in content
    assert "(docs/rfcs/README.md)" not in content


@pytest.mark.parametrize(
    "template_name",
    ["AGENTS.md.tmpl", "RULES.md.tmpl", "rules_swarm.md.tmpl", "rfcs_README.md.tmpl"],
)
def test_router_templates_fit_context_budget(template_name: str) -> None:
    content = load_template(template_name)
    assert content.isascii()
    assert len(content.splitlines()) <= 200
    assert len(content.encode("utf-8")) < 20_000


def test_vibe_toml_template_parses_with_load_config(tmp_path: Path) -> None:
    (tmp_path / "vibe.toml").write_text(load_template("vibe.toml.tmpl"), encoding="utf-8")
    cfg = load_config(tmp_path)
    assert cfg.version == 1
    assert cfg.repo.router_max_lines == 200
    assert cfg.repo.router_max_bytes == 20_000
    assert cfg.paths.routers == DEFAULT_ROUTERS
    assert cfg.paths.decisions_dir == "docs/decisions"
    assert cfg.paths.specs_dir == "docs/specs"
    assert cfg.paths.rfcs_dir == "docs/rfcs"
    assert cfg.gates.enabled == DEFAULT_ENABLED_GATES
    assert cfg.gates.protected_configs == DEFAULT_PROTECTED_CONFIGS
    assert cfg.gates.floor_patterns == ()
    assert cfg.commands.fast == ()
    assert cfg.commands.full == ()


@pytest.mark.parametrize(
    "template_name",
    [
        "../secret.tmpl",
        "sub/a.tmpl",
        "sub\\a.tmpl",
        "",
        "   ",
        "bad.txt",
    ],
)
def test_load_template_rejects_invalid_names(template_name: str) -> None:
    with pytest.raises(ValueError):
        load_template(template_name)


def test_load_template_missing_raises_file_not_found() -> None:
    with pytest.raises(FileNotFoundError):
        load_template("nonexistent.tmpl")


def test_pre_commit_template_prefers_venv_over_path() -> None:
    content = load_template("githooks_pre-commit.tmpl")
    win_venv = content.index(".venv/Scripts/vibe.exe")
    posix_venv = content.index(".venv/bin/vibe")
    path_lookup = content.index("command -v vibe")
    assert win_venv < posix_venv < path_lookup
    assert "VIBE_ALLOW_CONFIG_CHANGE" in content
    assert "--allow-config-change" in content
    assert "\r" not in content


def test_commit_msg_template_prefers_venv_over_path() -> None:
    content = load_template("githooks_commit-msg.tmpl")
    win_venv = content.index(".venv/Scripts/vibe.exe")
    posix_venv = content.index(".venv/bin/vibe")
    path_lookup = content.index("command -v vibe")
    assert win_venv < posix_venv < path_lookup
    assert 'check --gate commit-check --commit-msg-file="$1"' in content
    assert "exit 2" in content
    assert content.isascii()
    assert "\r" not in content


def test_agents_template_includes_conditional_worktree_rule() -> None:
    content = load_template("AGENTS.md.tmpl")
    assert "git worktree" in content
    assert "docs/rules/swarm.md" in content
    assert content.isascii()
    assert "\r" not in content
