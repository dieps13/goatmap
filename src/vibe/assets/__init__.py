"""Packaged starter templates and directory layout for repository initialization."""

from dataclasses import dataclass
from importlib.resources import files


@dataclass(frozen=True, slots=True)
class TemplateSpec:
    """Mapping from a target repository path to a packaged template file."""

    rel_path: str
    template_name: str
    managed_fence: bool = False


CORE_INIT_TEMPLATES: tuple[TemplateSpec, ...] = (
    TemplateSpec("AGENTS.md", "AGENTS.md.tmpl", managed_fence=True),
    TemplateSpec("vibe.toml", "vibe.toml.tmpl"),
    TemplateSpec(".vibe/.gitignore", "vibe_gitignore.tmpl"),
    TemplateSpec(".githooks/pre-commit", "githooks_pre-commit.tmpl"),
)

DOCS_INIT_TEMPLATES: tuple[TemplateSpec, ...] = (
    TemplateSpec("RULES.md", "RULES.md.tmpl"),
    TemplateSpec("docs/rules/swarm.md", "rules_swarm.md.tmpl"),
    TemplateSpec("docs/decisions/_template.md", "decisions_template.md.tmpl"),
    TemplateSpec("docs/specs/_feature_template.md", "specs_feature_template.md.tmpl"),
    TemplateSpec("docs/specs/_release_template.md", "specs_release_template.md.tmpl"),
    TemplateSpec("docs/rfcs/README.md", "rfcs_README.md.tmpl"),
    TemplateSpec("docs/rfcs/_template.md", "rfcs_template.md.tmpl"),
)

DOCS_EMPTY_DIRS: tuple[str, ...] = (
    "docs/specs/releases",
    "docs/specs/features",
    "docs/rfcs/open",
    "docs/rfcs/promoted",
    "docs/rfcs/rejected",
)

INIT_TEMPLATES: tuple[TemplateSpec, ...] = (*CORE_INIT_TEMPLATES, *DOCS_INIT_TEMPLATES)
INIT_EMPTY_DIRS: tuple[str, ...] = DOCS_EMPTY_DIRS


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


__all__ = [
    "CORE_INIT_TEMPLATES",
    "DOCS_EMPTY_DIRS",
    "DOCS_INIT_TEMPLATES",
    "INIT_EMPTY_DIRS",
    "INIT_TEMPLATES",
    "TemplateSpec",
    "load_template",
]
