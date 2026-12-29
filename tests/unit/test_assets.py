"""Unit tests for goatmap.assets packaged composable templates."""

import itertools
import tomllib

import pytest

from goatmap.assets import (
    INIT_EMPTY_DIRS,
    INIT_TEMPLATES,
    LAB_INIT_EMPTY_DIRS,
    LAB_INIT_TEMPLATES,
    LAB_LOCAL_INIT_EMPTY_DIRS,
    LAB_LOCAL_INIT_TEMPLATES,
    LOCAL_INIT_TEMPLATES,
    get_init_plan,
    load_template,
    render_template,
)

_PROFILES = ("prod", "lab", "rnd")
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


def test_all_v2_templates_load_and_are_ascii_clean() -> None:
    assert len(INIT_TEMPLATES) == 12
    assert len(LOCAL_INIT_TEMPLATES) == 10
    assert len(LAB_INIT_TEMPLATES) == 14
    assert len(LAB_LOCAL_INIT_TEMPLATES) == 12
    assert "goat/camp/logs" in INIT_EMPTY_DIRS
    assert "goat/camp/cache" in INIT_EMPTY_DIRS
    assert "goat/map/rfcs/threads" in INIT_EMPTY_DIRS
    assert "goat/map/rfcs/threads" in LAB_INIT_EMPTY_DIRS
    assert "goat/map/rfcs/threads" in LAB_LOCAL_INIT_EMPTY_DIRS
    assert "literature/archive" in LAB_INIT_EMPTY_DIRS
    assert "goat/literature/archive" in LAB_LOCAL_INIT_EMPTY_DIRS
    assert "goat/tracks/survey" in LAB_INIT_EMPTY_DIRS
    assert "goat/tracks/lab" in LAB_INIT_EMPTY_DIRS
    assert "goat/tracks/deliver" in LAB_INIT_EMPTY_DIRS
    assert "goat/tracks/debug" in LAB_INIT_EMPTY_DIRS

    for spec in (*INIT_TEMPLATES, *LAB_INIT_TEMPLATES):
        text = load_template(spec.template_name)
        assert text.strip() != ""
        assert text.isascii(), f"Non-ASCII characters found in {spec.template_name}"

    hook_text = load_template("githooks_pre-commit.tmpl")
    assert hook_text.strip() != ""
    assert hook_text.isascii()

    for snippet_name in _SNIPPET_NAMES:
        snippet = load_template(snippet_name)
        assert snippet.strip() != ""
        assert snippet.isascii()
        assert "](" not in snippet, f"Markdown link found in snippet {snippet_name}"


@pytest.mark.parametrize(
    ("profile", "mode", "reviewer"),
    list(itertools.product(_PROFILES, _MODES, _REVIEWERS)),
)
def test_all_profile_mode_reviewer_combinations_render_validly(
    profile: str,
    mode: str,
    reviewer: str,
) -> None:
    templates, _dirs = get_init_plan(profile, local=False)
    local_templates, _local_dirs = get_init_plan(profile, local=True)
    assert len(local_templates) == len(templates) - 2
    assert ".githooks/pre-commit" not in {s.rel_path for s in templates}

    hook_templates, _hook_dirs = get_init_plan(profile, local=False, hooks=True)
    hook_local_templates, _ = get_init_plan(profile, local=True, hooks=True)
    assert ".githooks/pre-commit" in {s.rel_path for s in hook_templates}
    assert ".githooks/pre-commit" not in {s.rel_path for s in hook_local_templates}

    rendered_by_path: dict[str, str] = {}
    for spec in templates:
        rendered = render_template(
            spec.template_name,
            profile=profile,
            mode=mode,
            reviewer=reviewer,
        )
        assert rendered.strip() != ""
        assert rendered.isascii(), (
            f"Non-ASCII in {spec.template_name} ({profile}/{mode}/{reviewer})"
        )
        assert "{{" not in rendered and "}}" not in rendered
        rendered_by_path[spec.rel_path] = rendered

    parsed_cfg = tomllib.loads(rendered_by_path["goat/config.toml"])
    assert parsed_cfg["version"] == 2
    assert parsed_cfg["profile"] == profile
    assert parsed_cfg["mode"] == mode
    assert parsed_cfg["reviewer"] == reviewer
    assert parsed_cfg["dag"]["enforce"] is True
    assert ("goat/TRAIL.md" in parsed_cfg["protected"]["files"]) is (mode == "strict")
    assert ("goat/LAWS.md" in parsed_cfg["protected"]["files"]) is (mode in ("guided", "strict"))
    assert ".githooks/*" not in parsed_cfg["protected"]["files"]
    hook_cfg_name = "goat_config.toml.tmpl" if profile == "prod" else "lab_config.toml.tmpl"
    parsed_hook_cfg = tomllib.loads(
        render_template(hook_cfg_name, profile=profile, mode=mode, reviewer=reviewer, hooks=True)
    )
    assert ".githooks/*" in parsed_hook_cfg["protected"]["files"]
    if profile == "lab":
        assert parsed_cfg["capabilities"] == {
            "specs": False,
            "briefs": True,
            "literature": True,
        }
        assert parsed_cfg["tracks"] == {
            "plan_tracks": ["lab", "deliver"],
            "log_tracks": ["survey", "debug"],
            "lab_tracks": ["lab"],
        }
        assert "literature/sources.bib" in rendered_by_path
        assert "literature/findings/_template.md" in rendered_by_path
        assert "literature/surveys/_template.md" not in rendered_by_path
        assert "goat/literature/sources.bib" in {s.rel_path for s in local_templates}
        assert "literature/sources.bib" not in {s.rel_path for s in local_templates}
    elif profile == "rnd":
        assert parsed_cfg["capabilities"] == {
            "specs": True,
            "briefs": True,
            "literature": True,
        }
        assert parsed_cfg["tracks"] == {
            "plan_tracks": ["build", "lab", "deliver"],
            "log_tracks": ["survey", "debug"],
            "lab_tracks": ["lab"],
        }
        assert "goat/map/specs/features/_template.md" in rendered_by_path
        assert "goat/map/briefs/_template.md" in rendered_by_path
        assert "literature/sources.bib" in rendered_by_path

    budgets = parsed_cfg["budgets"]
    assert len(rendered_by_path["AGENTS.md"].splitlines()) <= budgets["agents_max_lines"] - 2
    assert len(rendered_by_path["goat/LAWS.md"].splitlines()) <= budgets["laws_max_lines"]
    assert len(rendered_by_path["goat/TRAIL.md"].splitlines()) <= budgets["trail_max_lines"]
    assert len(rendered_by_path["goat/LEGEND.md"].splitlines()) <= budgets["legend_max_lines"]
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
        assert phrase in combined_policy, f"Missing invariant '{phrase}' ({profile}/{mode})"
    assert len(rendered_by_path["goat/LAWS.md"].splitlines()) <= 80
    assert len(rendered_by_path["goat/TRAIL.md"].splitlines()) <= 100
    if profile in ("lab", "rnd"):
        assert "Benchmark Vetting" in combined_policy
        assert "inconclusive" in combined_policy
        assert len(rendered_by_path["AGENTS.md"].splitlines()) <= 55
        assert len(rendered_by_path["goat/LEGEND.md"].splitlines()) <= 75


@pytest.mark.parametrize(
    "caps",
    [("briefs", "literature"), ("specs", "briefs"), ("specs",)],
)
def test_custom_capability_combinations_render_validly(caps: tuple[str, ...]) -> None:
    templates, dirs = get_init_plan("prod", capabilities=caps)
    rendered = {
        spec.rel_path: render_template(spec.template_name, capabilities=caps)
        for spec in templates
    }
    parsed = tomllib.loads(rendered["goat/config.toml"])
    assert parsed["capabilities"] == {
        "specs": "specs" in caps,
        "briefs": "briefs" in caps,
        "literature": "literature" in caps,
    }
    assert ("goat/tracks/build" in dirs) is ("specs" in caps)
    assert ("goat/tracks/lab" in dirs) is ("briefs" in caps)
    assert ("goat/tracks/survey" in dirs) is ("literature" in caps)
    assert "goat/tracks/debug" in dirs
    for text in rendered.values():
        assert "{{" not in text and "}}" not in text
        assert text.isascii()


def test_render_template_default_reviewer_and_validation() -> None:
    cruise_cfg = tomllib.loads(
        render_template("goat_config.toml.tmpl", profile="prod", mode="cruise")
    )
    guided_cfg = tomllib.loads(
        render_template("goat_config.toml.tmpl", profile="prod", mode="guided")
    )
    strict_cfg = tomllib.loads(
        render_template("lab_config.toml.tmpl", profile="lab", mode="strict")
    )
    assert cruise_cfg["reviewer"] == "agent"
    assert guided_cfg["reviewer"] == "both"
    assert strict_cfg["reviewer"] == "both"

    with pytest.raises(ValueError, match="Invalid profile"):
        get_init_plan("unknown")
    with pytest.raises(ValueError, match="Invalid profile"):
        render_template("goat_config.toml.tmpl", profile="unknown")
    with pytest.raises(ValueError, match="Invalid mode"):
        render_template("goat_config.toml.tmpl", mode="unknown")
    with pytest.raises(ValueError, match="Invalid reviewer"):
        render_template("goat_config.toml.tmpl", reviewer="unknown")


def test_load_template_rejects_traversal_and_invalid_names() -> None:
    for bad in ("", "../LAWS.md.tmpl", "sub/a.tmpl", "a\\b.tmpl", "README.md"):
        with pytest.raises(ValueError, match="Invalid template name"):
            load_template(bad)
