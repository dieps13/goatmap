"""Packaged starter templates and directory layout for Vibe v2 initialization."""

import json
from dataclasses import dataclass
from importlib.resources import files

_VALID_PROFILES = frozenset({"prod", "lab"})
_VALID_MODES = frozenset({"cruise", "guided", "strict"})
_VALID_REVIEWERS = frozenset({"human", "agent", "both"})

_PROTECTED_BY_MODE: dict[str, tuple[str, ...]] = {
    "cruise": ("vibe/config.toml", ".githooks/*"),
    "guided": ("vibe/config.toml", "vibe/RULES.md", ".githooks/*"),
    "strict": ("vibe/config.toml", "vibe/RULES.md", "vibe/PROCESS.md", ".githooks/*"),
}


@dataclass(frozen=True, slots=True)
class TemplateSpec:
    """Mapping from a target repository path to a packaged template file."""

    rel_path: str
    template_name: str
    managed_fence: bool = False


LOCAL_INIT_TEMPLATES: tuple[TemplateSpec, ...] = (
    TemplateSpec("vibe/.gitignore", "vibe_gitignore.tmpl"),
    TemplateSpec("vibe/config.toml", "vibe_config.toml.tmpl"),
    TemplateSpec("vibe/RULES.md", "RULES.md.tmpl"),
    TemplateSpec("vibe/PROCESS.md", "PROCESS.md.tmpl"),
    TemplateSpec("vibe/TERMS.md", "TERMS.md.tmpl"),
    TemplateSpec("vibe/docs/stds/_template.md", "stds_template.md.tmpl"),
    TemplateSpec("vibe/docs/stds/commit.md", "stds_commit.md.tmpl"),
    TemplateSpec("vibe/docs/stds/decisions.md", "stds_decisions.md.tmpl"),
    TemplateSpec("vibe/docs/stds/swarm.md", "stds_swarm.md.tmpl"),
    TemplateSpec("vibe/docs/stds/testing.md", "stds_testing.md.tmpl"),
    TemplateSpec("vibe/docs/specs/releases/_template.md", "specs_release_template.md.tmpl"),
    TemplateSpec("vibe/docs/specs/features/_template.md", "specs_feature_template.md.tmpl"),
    TemplateSpec("vibe/docs/adrs/_template.md", "adrs_template.md.tmpl"),
    TemplateSpec("vibe/docs/rfcs/_template.md", "rfcs_template.md.tmpl"),
)

INIT_TEMPLATES: tuple[TemplateSpec, ...] = (
    TemplateSpec("README.md", "README.md.tmpl"),
    TemplateSpec("AGENTS.md", "AGENTS.md.tmpl", managed_fence=True),
    *LOCAL_INIT_TEMPLATES,
    TemplateSpec(".githooks/pre-commit", "githooks_pre-commit.tmpl"),
)

INIT_EMPTY_DIRS: tuple[str, ...] = (
    "vibe/docs/rfcs/open",
    "vibe/docs/rfcs/promoted",
    "vibe/docs/rfcs/rejected",
    "vibe/works/build",
    "vibe/works/debug",
    "vibe/tools/checks",
    "vibe/tmp/logs",
    "vibe/tmp/cache",
)

LAB_LOCAL_INIT_TEMPLATES: tuple[TemplateSpec, ...] = (
    TemplateSpec("vibe/.gitignore", "lab_gitignore.tmpl"),
    TemplateSpec("vibe/config.toml", "lab_config.toml.tmpl"),
    TemplateSpec("vibe/RULES.md", "lab_RULES.md.tmpl"),
    TemplateSpec("vibe/PROCESS.md", "lab_PROCESS.md.tmpl"),
    TemplateSpec("vibe/TERMS.md", "lab_TERMS.md.tmpl"),
    TemplateSpec("vibe/refs/sources.bib", "lab_sources.bib.tmpl"),
    TemplateSpec("vibe/docs/stds/_template.md", "stds_template.md.tmpl"),
    TemplateSpec("vibe/docs/stds/commit.md", "stds_commit.md.tmpl"),
    TemplateSpec("vibe/docs/stds/decisions.md", "stds_decisions.md.tmpl"),
    TemplateSpec("vibe/docs/stds/swarm.md", "stds_swarm.md.tmpl"),
    TemplateSpec("vibe/docs/stds/testing.md", "stds_testing.md.tmpl"),
    TemplateSpec("vibe/docs/stds/citations.md", "stds_citations.md.tmpl"),
    TemplateSpec("vibe/docs/stds/experiments.md", "stds_experiments.md.tmpl"),
    TemplateSpec("vibe/docs/protocol/_template.md", "protocol_template.md.tmpl"),
    TemplateSpec("vibe/docs/lit/papers/_template.md", "lit_paper_template.md.tmpl"),
    TemplateSpec("vibe/docs/lit/surveys/_template.md", "lit_survey_template.md.tmpl"),
    TemplateSpec("vibe/docs/adrs/_template.md", "adrs_template.md.tmpl"),
    TemplateSpec("vibe/docs/rfcs/_template.md", "rfcs_template.md.tmpl"),
)

LAB_INIT_TEMPLATES: tuple[TemplateSpec, ...] = (
    TemplateSpec("README.md", "lab_README.md.tmpl"),
    TemplateSpec("AGENTS.md", "lab_AGENTS.md.tmpl", managed_fence=True),
    *LAB_LOCAL_INIT_TEMPLATES,
    TemplateSpec(".githooks/pre-commit", "githooks_pre-commit.tmpl"),
)

LAB_INIT_EMPTY_DIRS: tuple[str, ...] = (
    "vibe/refs/pdfs",
    "vibe/docs/rfcs/open",
    "vibe/docs/rfcs/promoted",
    "vibe/docs/rfcs/rejected",
    "vibe/works/survey",
    "vibe/works/lab",
    "vibe/works/deliver",
    "vibe/tools/checks",
    "vibe/tmp/logs",
    "vibe/tmp/cache",
)


def load_template(template_name: str) -> str:
    """Load a UTF-8 template by bare filename from vibe.assets/templates."""
    if (
        not template_name.strip()
        or "/" in template_name
        or "\\" in template_name
        or ".." in template_name
        or not template_name.endswith(".tmpl")
    ):
        raise ValueError(
            f"Invalid template name '{template_name}': "
            "expected a bare filename ending in '.tmpl' with no path separators or '..'."
        )
    return (
        files("vibe.assets")
        .joinpath("templates", template_name)
        .read_text(encoding="utf-8")
    )


def get_init_plan(
    profile: str = "prod",
    *,
    local: bool = False,
) -> tuple[tuple[TemplateSpec, ...], tuple[str, ...]]:
    """Return (templates, empty_dirs) for the requested profile and local mode."""
    if profile not in _VALID_PROFILES:
        raise ValueError(f"Invalid profile '{profile}': expected one of 'prod', 'lab'.")
    if profile == "lab":
        templates = LAB_LOCAL_INIT_TEMPLATES if local else LAB_INIT_TEMPLATES
        return templates, LAB_INIT_EMPTY_DIRS
    templates = LOCAL_INIT_TEMPLATES if local else INIT_TEMPLATES
    return templates, INIT_EMPTY_DIRS


def render_template(
    template_name: str,
    *,
    profile: str = "prod",
    mode: str = "guided",
    reviewer: str | None = None,
) -> str:
    """Load and render a template with profile, mode, reviewer, and snippet placeholders."""
    if profile not in _VALID_PROFILES:
        raise ValueError(f"Invalid profile '{profile}': expected one of 'prod', 'lab'.")
    if mode not in _VALID_MODES:
        raise ValueError(f"Invalid mode '{mode}': expected one of 'cruise', 'guided', 'strict'.")
    effective_reviewer = ("agent" if mode == "cruise" else "both") if reviewer is None else reviewer
    if effective_reviewer not in _VALID_REVIEWERS:
        raise ValueError(
            f"Invalid reviewer '{effective_reviewer}': expected one of 'human', 'agent', 'both'."
        )

    text = load_template(template_name)
    protected_toml = json.dumps(list(_PROTECTED_BY_MODE[mode]), ensure_ascii=True)
    replacements = {
        "{{PROFILE}}": profile,
        "{{MODE}}": mode,
        "{{REVIEWER}}": effective_reviewer,
        "{{PROTECTED_FILES_TOML}}": protected_toml,
    }
    for token, value in replacements.items():
        if token in text:
            text = text.replace(token, value)

    snippet_tokens = {
        "{{MODE_POLICY}}": f"mode_{mode}.tmpl",
        "{{MODE_RULE}}": f"mode_rule_{mode}.tmpl",
        "{{REVIEWER_POLICY}}": f"reviewer_{effective_reviewer}.tmpl",
    }
    for token, snippet_name in snippet_tokens.items():
        if token in text:
            text = text.replace(token, load_template(snippet_name).strip())
    return text


__all__ = [
    "INIT_EMPTY_DIRS",
    "INIT_TEMPLATES",
    "LAB_INIT_EMPTY_DIRS",
    "LAB_INIT_TEMPLATES",
    "LAB_LOCAL_INIT_TEMPLATES",
    "LOCAL_INIT_TEMPLATES",
    "TemplateSpec",
    "get_init_plan",
    "load_template",
    "render_template",
]
