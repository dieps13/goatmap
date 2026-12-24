"""Packaged starter templates and directory layout for Vibe v2 initialization."""

from dataclasses import dataclass
from importlib.resources import files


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
    "INIT_EMPTY_DIRS",
    "INIT_TEMPLATES",
    "LOCAL_INIT_TEMPLATES",
    "TemplateSpec",
    "load_template",
]
