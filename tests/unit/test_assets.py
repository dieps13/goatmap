"""Unit tests for baa.assets packaged composable templates."""

import itertools
import tomllib
from pathlib import Path

import pytest

from baa.assets import (
    INIT_EMPTY_DIRS,
    INIT_TEMPLATES,
    LOCAL_INIT_TEMPLATES,
    get_init_plan,
    load_template,
    render_template,
)
from baa.core import load_config

_CAPABILITY_SETS: tuple[tuple[str, ...], ...] = (
    ("specs",),
    ("briefs", "literature"),
    ("specs", "briefs", "literature"),
    ("specs", "briefs"),
    (),
)
_MODES = ("cruise", "guided", "strict")
_REVIEWERS = ("human", "agent", "both")
_SNIPPET_NAMES = (
    "mode_cruise.tmpl",
    "mode_guided.tmpl",
    "mode_strict.tmpl",
    "mode_rule_cruise.tmpl",
    "mode_rule_guided.tmpl",
    "mode_rule_strict.tmpl",
    "reviewer_human.tmpl",
    "reviewer_agent.tmpl",
    "reviewer_both.tmpl",
)
_TEMPLATES_DIR = Path(__file__).resolve().parents[2] / "src" / "baa" / "assets" / "templates"


def test_all_v2_templates_load_and_are_ascii_clean() -> None:
    assert len(INIT_TEMPLATES) == 12
    assert len(LOCAL_INIT_TEMPLATES) == 10
    assert "goat/camp/logs" in INIT_EMPTY_DIRS
    assert "goat/camp/cache" in INIT_EMPTY_DIRS
    assert "goat/map/rfcs/threads" in INIT_EMPTY_DIRS
    assert not (_TEMPLATES_DIR / "githooks_pre-commit.tmpl").exists()
    assert not (_TEMPLATES_DIR / "lab_config.toml.tmpl").exists()

    research_templates, research_dirs = get_init_plan(("briefs", "literature"), local=False)
    _local_res_templates, local_res_dirs = get_init_plan(("briefs", "literature"), local=True)
    assert "literature/archive" in research_dirs
    assert "goat/literature/archive" in local_res_dirs
    assert "goat/tracks/survey" in research_dirs
    assert "goat/tracks/lab" in research_dirs
    assert "goat/tracks/deliver" in research_dirs
    assert "goat/tracks/debug" in research_dirs

    for spec in (*INIT_TEMPLATES, *research_templates):
        text = load_template(spec.template_name)
        assert text.strip() != ""
        assert text.isascii(), f"Non-ASCII characters found in {spec.template_name}"

    for snippet_name in _SNIPPET_NAMES:
        snippet = load_template(snippet_name)
        assert snippet.strip() != ""
        assert snippet.isascii()
        assert "](" not in snippet, f"Markdown link found in snippet {snippet_name}"


@pytest.mark.parametrize(
    ("caps", "mode", "reviewer"),
    list(itertools.product(_CAPABILITY_SETS, _MODES, _REVIEWERS)),
)
def test_all_capability_mode_reviewer_combinations_render_validly(
    tmp_path: Path,
    caps: tuple[str, ...],
    mode: str,
    reviewer: str,
) -> None:
    templates, dirs = get_init_plan(caps, local=False)
    local_templates, _local_dirs = get_init_plan(caps, local=True)
    assert len(local_templates) == len(templates) - 2
    assert ".githooks/pre-commit" not in {s.rel_path for s in templates}

    rendered_by_path: dict[str, str] = {}
    for spec in templates:
        rendered = render_template(
            spec.template_name,
            capabilities=caps,
            mode=mode,
            reviewer=reviewer,
        )
        assert rendered.strip() != ""
        assert rendered.isascii(), (
            f"Non-ASCII in {spec.template_name} ({caps}/{mode}/{reviewer})"
        )
        assert "{{" not in rendered and "}}" not in rendered
        rendered_by_path[spec.rel_path] = rendered

    cfg_text = rendered_by_path["goat/config.toml"]
    parsed_cfg = tomllib.loads(cfg_text)
    assert "version" not in parsed_cfg
    assert "profile" not in parsed_cfg
    assert "mode" not in parsed_cfg
    assert "reviewer" not in parsed_cfg
    assert parsed_cfg["capabilities"] == {
        "specs": "specs" in caps,
        "briefs": "briefs" in caps,
        "literature": "literature" in caps,
    }
    assert ("goat/TRAIL.md" in parsed_cfg["protected"]["files"]) is (mode == "strict")
    assert ("goat/LAWS.md" in parsed_cfg["protected"]["files"]) is (mode in ("guided", "strict"))
    assert ".githooks/*" not in parsed_cfg["protected"]["files"]

    cfg_path = tmp_path / "goat" / "config.toml"
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    cfg_path.write_text(cfg_text, encoding="utf-8")
    loaded = load_config(tmp_path)
    assert loaded.version == 2
    assert loaded.dag.enforce is True
    assert loaded.capabilities.specs is ("specs" in caps)
    assert loaded.capabilities.briefs is ("briefs" in caps)
    assert loaded.capabilities.literature is ("literature" in caps)

    assert ("goat/tracks/build" in dirs) is ("specs" in caps)
    assert ("goat/tracks/lab" in dirs) is ("briefs" in caps)
    assert ("goat/tracks/survey" in dirs) is ("literature" in caps)
    assert "goat/tracks/debug" in dirs
    if "literature" in caps:
        assert "literature/sources.bib" in rendered_by_path
        assert "literature/findings/_template.md" in rendered_by_path
        assert "literature/surveys/_template.md" not in rendered_by_path
        assert "goat/literature/sources.bib" in {s.rel_path for s in local_templates}
        assert "literature/sources.bib" not in {s.rel_path for s in local_templates}

    budgets = loaded.budgets
    assert len(rendered_by_path["AGENTS.md"].splitlines()) <= budgets.agents_max_lines - 2
    assert len(rendered_by_path["goat/LAWS.md"].splitlines()) <= budgets.laws_max_lines
    assert len(rendered_by_path["goat/TRAIL.md"].splitlines()) <= budgets.trail_max_lines
    assert len(rendered_by_path["goat/LEGEND.md"].splitlines()) <= budgets.legend_max_lines
    assert "](" not in rendered_by_path["goat/LEGEND.md"]
    assert "goat/craft/_template.md" in rendered_by_path
    assert "](craft/" not in rendered_by_path["goat/LAWS.md"]
    assert "](craft/" not in rendered_by_path["goat/TRAIL.md"]
    combined_policy = rendered_by_path["goat/LAWS.md"] + "\n" + rendered_by_path["goat/TRAIL.md"]
    for phrase in (
        "Never cut",
        "Never infer approval",
        "incomplete plan",
        "grep every caller",
        "2 failed fixes",
        "3 failed fixes",
        "fresh",
        "falsifies the report",
        "push back",
        "Prove It Fails",
        "fix diff",
        "goat/gear/",
    ):
        assert phrase in combined_policy, f"Missing invariant '{phrase}' ({caps}/{mode})"
    assert len(rendered_by_path["goat/LAWS.md"].splitlines()) <= 80
    assert len(rendered_by_path["goat/TRAIL.md"].splitlines()) <= 100
    if "briefs" in caps or "literature" in caps:
        assert "Benchmark Vetting" in combined_policy
        assert "inconclusive" in combined_policy
        assert len(rendered_by_path["AGENTS.md"].splitlines()) <= 55
        assert len(rendered_by_path["goat/LEGEND.md"].splitlines()) <= 75


def test_render_template_default_reviewer_and_validation() -> None:
    cruise_readme = render_template(
        "lab_README.md.tmpl", capabilities=("briefs", "literature"), mode="cruise"
    )
    guided_readme = render_template(
        "lab_README.md.tmpl", capabilities=("briefs", "literature"), mode="guided"
    )
    assert "capabilities=briefs,literature" in cruise_readme
    assert "reviewer=agent" in cruise_readme
    assert "reviewer=both" in guided_readme

    with pytest.raises(ValueError, match="Invalid capability"):
        get_init_plan(("unknown",))
    with pytest.raises(ValueError, match="Invalid capability"):
        render_template("goat_config.toml.tmpl", capabilities=("unknown",))
    with pytest.raises(ValueError, match="Invalid mode"):
        render_template("goat_config.toml.tmpl", mode="unknown")
    with pytest.raises(ValueError, match="Invalid reviewer"):
        render_template("goat_config.toml.tmpl", reviewer="unknown")


def test_load_template_rejects_traversal_and_invalid_names() -> None:
    for bad in ("", "../LAWS.md.tmpl", "sub/a.tmpl", "a\\b.tmpl", "README.md"):
        with pytest.raises(ValueError, match="Invalid template name"):
            load_template(bad)
