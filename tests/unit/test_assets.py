"""Unit tests for vibe.assets packaged v2 templates."""

import tomllib

import pytest

from vibe.assets import INIT_EMPTY_DIRS, INIT_TEMPLATES, LOCAL_INIT_TEMPLATES, load_template


def test_all_v2_templates_load_and_are_ascii_clean() -> None:
    assert len(INIT_TEMPLATES) == 17
    assert len(LOCAL_INIT_TEMPLATES) == 14
    assert "vibe/tmp/logs" in INIT_EMPTY_DIRS
    assert "vibe/tmp/cache" in INIT_EMPTY_DIRS

    for spec in INIT_TEMPLATES:
        text = load_template(spec.template_name)
        assert text.strip() != ""
        assert text.isascii(), f"Non-ASCII characters found in {spec.template_name}"

    parsed_cfg = tomllib.loads(load_template("vibe_config.toml.tmpl"))
    assert parsed_cfg["version"] == 2
    assert parsed_cfg["dag"]["enforce"] is True

    budgets = parsed_cfg["budgets"]
    assert len(load_template("AGENTS.md.tmpl").splitlines()) <= budgets["agents_max_lines"] - 2
    assert len(load_template("RULES.md.tmpl").splitlines()) <= budgets["rules_max_lines"]
    assert len(load_template("PROCESS.md.tmpl").splitlines()) <= budgets["process_max_lines"]
    assert len(load_template("TERMS.md.tmpl").splitlines()) <= budgets["terms_max_lines"]


def test_load_template_rejects_traversal_and_invalid_names() -> None:
    for bad in ("", "../RULES.md.tmpl", "sub/a.tmpl", "a\\b.tmpl", "README.md"):
        with pytest.raises(ValueError, match="Invalid template name"):
            load_template(bad)
