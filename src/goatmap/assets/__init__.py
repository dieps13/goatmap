"""Packaged starter templates and directory layout for Goatmap initialization."""

import json
from dataclasses import dataclass
from importlib.resources import files

_VALID_PROFILES = frozenset({"prod", "lab"})
_VALID_MODES = frozenset({"cruise", "guided", "strict"})
_VALID_REVIEWERS = frozenset({"human", "agent", "both"})

_PROTECTED_BY_MODE: dict[str, tuple[str, ...]] = {
    "cruise": ("goat/config.toml", ".githooks/*"),
    "guided": ("goat/config.toml", "goat/LAWS.md", ".githooks/*"),
    "strict": ("goat/config.toml", "goat/LAWS.md", "goat/TRAIL.md", ".githooks/*"),
}


@dataclass(frozen=True, slots=True)
class TemplateSpec:
    """Mapping from a target repository path to a packaged template file."""

    rel_path: str
    template_name: str
    managed_fence: bool = False


LOCAL_INIT_TEMPLATES: tuple[TemplateSpec, ...] = (
    TemplateSpec("goat/.gitignore", "goat_gitignore.tmpl"),
    TemplateSpec("goat/config.toml", "goat_config.toml.tmpl"),
    TemplateSpec("goat/LAWS.md", "LAWS.md.tmpl"),
    TemplateSpec("goat/TRAIL.md", "TRAIL.md.tmpl"),
    TemplateSpec("goat/LEGEND.md", "LEGEND.md.tmpl"),
    TemplateSpec("goat/craft/_template.md", "craft_template.md.tmpl"),
    TemplateSpec("goat/map/specs/releases/_template.md", "specs_release_template.md.tmpl"),
    TemplateSpec("goat/map/specs/features/_template.md", "specs_feature_template.md.tmpl"),
    TemplateSpec("goat/map/adrs/_template.md", "adrs_template.md.tmpl"),
    TemplateSpec("goat/map/rfcs/_template.md", "rfcs_template.md.tmpl"),
)

INIT_TEMPLATES: tuple[TemplateSpec, ...] = (
    TemplateSpec("README.md", "README.md.tmpl"),
    TemplateSpec("AGENTS.md", "AGENTS.md.tmpl", managed_fence=True),
    *LOCAL_INIT_TEMPLATES,
    TemplateSpec(".githooks/pre-commit", "githooks_pre-commit.tmpl"),
)

INIT_EMPTY_DIRS: tuple[str, ...] = (
    "goat/map/rfcs/threads",
    "goat/map/rfcs/open",
    "goat/map/rfcs/promoted",
    "goat/map/rfcs/rejected",
    "goat/tracks/build",
    "goat/tracks/debug",
    "goat/gear",
    "goat/camp/logs",
    "goat/camp/cache",
)

_LAB_CORE_TEMPLATES: tuple[TemplateSpec, ...] = (
    TemplateSpec("goat/.gitignore", "lab_gitignore.tmpl"),
    TemplateSpec("goat/config.toml", "lab_config.toml.tmpl"),
    TemplateSpec("goat/LAWS.md", "lab_LAWS.md.tmpl"),
    TemplateSpec("goat/TRAIL.md", "lab_TRAIL.md.tmpl"),
    TemplateSpec("goat/LEGEND.md", "lab_LEGEND.md.tmpl"),
    TemplateSpec("goat/craft/_template.md", "craft_template.md.tmpl"),
    TemplateSpec("goat/map/briefs/_template.md", "brief_template.md.tmpl"),
    TemplateSpec("goat/map/adrs/_template.md", "adrs_template.md.tmpl"),
    TemplateSpec("goat/map/rfcs/_template.md", "rfcs_template.md.tmpl"),
)

LAB_LOCAL_INIT_TEMPLATES: tuple[TemplateSpec, ...] = (
    *_LAB_CORE_TEMPLATES,
    TemplateSpec("goat/literature/.gitignore", "lit_gitignore.tmpl"),
    TemplateSpec("goat/literature/sources.bib", "lab_sources.bib.tmpl"),
    TemplateSpec("goat/literature/findings/_template.md", "lit_finding_template.md.tmpl"),
    TemplateSpec("goat/literature/surveys/_template.md", "lit_survey_template.md.tmpl"),
)

LAB_INIT_TEMPLATES: tuple[TemplateSpec, ...] = (
    TemplateSpec("README.md", "lab_README.md.tmpl"),
    TemplateSpec("AGENTS.md", "lab_AGENTS.md.tmpl", managed_fence=True),
    *_LAB_CORE_TEMPLATES,
    TemplateSpec("literature/.gitignore", "lit_gitignore.tmpl"),
    TemplateSpec("literature/sources.bib", "lab_sources.bib.tmpl"),
    TemplateSpec("literature/findings/_template.md", "lit_finding_template.md.tmpl"),
    TemplateSpec("literature/surveys/_template.md", "lit_survey_template.md.tmpl"),
    TemplateSpec(".githooks/pre-commit", "githooks_pre-commit.tmpl"),
)

_LAB_SHARED_EMPTY_DIRS: tuple[str, ...] = (
    "goat/map/rfcs/threads",
    "goat/map/rfcs/open",
    "goat/map/rfcs/promoted",
    "goat/map/rfcs/rejected",
    "goat/tracks/survey",
    "goat/tracks/lab",
    "goat/tracks/deliver",
    "goat/gear",
    "goat/camp/logs",
    "goat/camp/cache",
)

LAB_INIT_EMPTY_DIRS: tuple[str, ...] = (
    "literature/archive",
    *_LAB_SHARED_EMPTY_DIRS,
)

LAB_LOCAL_INIT_EMPTY_DIRS: tuple[str, ...] = (
    "goat/literature/archive",
    *_LAB_SHARED_EMPTY_DIRS,
)


def load_template(template_name: str) -> str:
    """Load a UTF-8 template by bare filename from goatmap.assets/templates."""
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
        files("goatmap.assets")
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
        if local:
            return LAB_LOCAL_INIT_TEMPLATES, LAB_LOCAL_INIT_EMPTY_DIRS
        return LAB_INIT_TEMPLATES, LAB_INIT_EMPTY_DIRS
    templates = LOCAL_INIT_TEMPLATES if local else INIT_TEMPLATES
    return templates, INIT_EMPTY_DIRS


def render_template(
    template_name: str,
    *,
    profile: str = "prod",
    mode: str = "guided",
    reviewer: str | None = None,
    protect_branches: tuple[str, ...] = (),
    protect_after_tag: str = "",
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
    if protect_branches or protect_after_tag:
        branches_toml = json.dumps(list(protect_branches), ensure_ascii=True)
        tag_toml = json.dumps(protect_after_tag, ensure_ascii=True)
        git_section_toml = (
            f"[git]\nprotect_branches = {branches_toml}\nprotect_after_tag = {tag_toml}\n\n"
        )
    else:
        git_section_toml = ""
    replacements = {
        "{{PROFILE}}": profile,
        "{{MODE}}": mode,
        "{{REVIEWER}}": effective_reviewer,
        "{{PROTECTED_FILES_TOML}}": protected_toml,
        "{{GIT_SECTION_TOML}}": git_section_toml,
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
    "LAB_LOCAL_INIT_EMPTY_DIRS",
    "LAB_LOCAL_INIT_TEMPLATES",
    "LOCAL_INIT_TEMPLATES",
    "TemplateSpec",
    "get_init_plan",
    "load_template",
    "render_template",
]
