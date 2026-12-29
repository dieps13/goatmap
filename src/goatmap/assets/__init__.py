"""Packaged starter templates and directory layout for Goatmap initialization."""

import json
from dataclasses import dataclass
from importlib.resources import files

_VALID_PROFILES = frozenset({"prod", "lab", "rnd"})
_VALID_CAPABILITIES = frozenset({"specs", "briefs", "literature"})
_VALID_MODES = frozenset({"cruise", "guided", "strict"})
_VALID_REVIEWERS = frozenset({"human", "agent", "both"})

_PROTECTED_BY_MODE: dict[str, tuple[str, ...]] = {
    "cruise": ("goat/config.toml",),
    "guided": ("goat/config.toml", "goat/LAWS.md"),
    "strict": ("goat/config.toml", "goat/LAWS.md", "goat/TRAIL.md"),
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

_HOOK_TEMPLATE = TemplateSpec(".githooks/pre-commit", "githooks_pre-commit.tmpl")

INIT_TEMPLATES: tuple[TemplateSpec, ...] = (
    TemplateSpec("README.md", "README.md.tmpl"),
    TemplateSpec("AGENTS.md", "AGENTS.md.tmpl", managed_fence=True),
    *LOCAL_INIT_TEMPLATES,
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
)

LAB_INIT_TEMPLATES: tuple[TemplateSpec, ...] = (
    TemplateSpec("README.md", "lab_README.md.tmpl"),
    TemplateSpec("AGENTS.md", "lab_AGENTS.md.tmpl", managed_fence=True),
    *_LAB_CORE_TEMPLATES,
    TemplateSpec("literature/.gitignore", "lit_gitignore.tmpl"),
    TemplateSpec("literature/sources.bib", "lab_sources.bib.tmpl"),
    TemplateSpec("literature/findings/_template.md", "lit_finding_template.md.tmpl"),
)

_LAB_SHARED_EMPTY_DIRS: tuple[str, ...] = (
    "goat/map/rfcs/threads",
    "goat/map/rfcs/open",
    "goat/map/rfcs/promoted",
    "goat/map/rfcs/rejected",
    "goat/tracks/survey",
    "goat/tracks/lab",
    "goat/tracks/deliver",
    "goat/tracks/debug",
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

_SHARED_BASE_EMPTY_DIRS: tuple[str, ...] = (
    "goat/map/rfcs/threads",
    "goat/map/rfcs/open",
    "goat/map/rfcs/promoted",
    "goat/map/rfcs/rejected",
    "goat/tracks/debug",
    "goat/gear",
    "goat/camp/logs",
    "goat/camp/cache",
)


def _resolve_capabilities(
    profile: str,
    capabilities: tuple[str, ...] | None,
) -> tuple[bool, bool, bool]:
    if profile not in _VALID_PROFILES:
        raise ValueError(f"Invalid profile '{profile}': expected one of 'prod', 'lab', 'rnd'.")
    if capabilities is not None:
        if not capabilities:
            raise ValueError(
                "Invalid capabilities: specify at least one of 'specs', 'briefs', 'literature'."
            )
        invalid = sorted(set(capabilities) - _VALID_CAPABILITIES)
        if invalid:
            raise ValueError(
                f"Invalid capability '{invalid[0]}': "
                "expected one of 'specs', 'briefs', 'literature'."
            )
        selected = set(capabilities)
        return ("specs" in selected, "briefs" in selected, "literature" in selected)
    if profile == "lab":
        return (False, True, True)
    if profile == "rnd":
        return (True, True, True)
    return (True, False, False)


def _tracks_for_flags(
    specs: bool, briefs: bool, literature: bool
) -> tuple[list[str], list[str], list[str]]:
    plan: list[str] = []
    if specs:
        plan.append("build")
    if briefs:
        plan.extend(("lab", "deliver"))
    log: list[str] = []
    if literature:
        log.append("survey")
    log.append("debug")
    lab = ["lab"] if briefs else []
    return plan, log, lab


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
    hooks: bool = False,
    capabilities: tuple[str, ...] | None = None,
) -> tuple[tuple[TemplateSpec, ...], tuple[str, ...]]:
    """Return (templates, empty_dirs) for the requested preset/capabilities and local mode."""
    specs, briefs, literature = _resolve_capabilities(profile, capabilities)
    if capabilities is None and profile == "prod":
        base = LOCAL_INIT_TEMPLATES if local else INIT_TEMPLATES
        return ((*base, _HOOK_TEMPLATE) if (hooks and not local) else base), INIT_EMPTY_DIRS
    if capabilities is None and profile == "lab":
        if local:
            return LAB_LOCAL_INIT_TEMPLATES, LAB_LOCAL_INIT_EMPTY_DIRS
        base = (*LAB_INIT_TEMPLATES, _HOOK_TEMPLATE) if hooks else LAB_INIT_TEMPLATES
        return base, LAB_INIT_EMPTY_DIRS

    use_prod_core = specs and not briefs and not literature
    core_templates: list[TemplateSpec] = []
    if not local:
        core_templates.append(
            TemplateSpec("README.md", "README.md.tmpl" if use_prod_core else "lab_README.md.tmpl")
        )
        core_templates.append(
            TemplateSpec(
                "AGENTS.md",
                "AGENTS.md.tmpl" if use_prod_core else "lab_AGENTS.md.tmpl",
                managed_fence=True,
            )
        )
    core_templates.extend(
        (
            TemplateSpec(
                "goat/.gitignore",
                "goat_gitignore.tmpl" if use_prod_core else "lab_gitignore.tmpl",
            ),
            TemplateSpec(
                "goat/config.toml",
                "goat_config.toml.tmpl" if use_prod_core else "lab_config.toml.tmpl",
            ),
            TemplateSpec("goat/LAWS.md", "LAWS.md.tmpl" if use_prod_core else "lab_LAWS.md.tmpl"),
            TemplateSpec(
                "goat/TRAIL.md", "TRAIL.md.tmpl" if use_prod_core else "lab_TRAIL.md.tmpl"
            ),
            TemplateSpec(
                "goat/LEGEND.md", "LEGEND.md.tmpl" if use_prod_core else "lab_LEGEND.md.tmpl"
            ),
            TemplateSpec("goat/craft/_template.md", "craft_template.md.tmpl"),
        )
    )
    if specs:
        core_templates.append(
            TemplateSpec("goat/map/specs/releases/_template.md", "specs_release_template.md.tmpl")
        )
        core_templates.append(
            TemplateSpec("goat/map/specs/features/_template.md", "specs_feature_template.md.tmpl")
        )
    if briefs:
        core_templates.append(
            TemplateSpec("goat/map/briefs/_template.md", "brief_template.md.tmpl")
        )
    core_templates.append(TemplateSpec("goat/map/adrs/_template.md", "adrs_template.md.tmpl"))
    core_templates.append(TemplateSpec("goat/map/rfcs/_template.md", "rfcs_template.md.tmpl"))
    if literature:
        lit_prefix = "goat/literature" if local else "literature"
        core_templates.extend(
            (
                TemplateSpec(f"{lit_prefix}/.gitignore", "lit_gitignore.tmpl"),
                TemplateSpec(f"{lit_prefix}/sources.bib", "lab_sources.bib.tmpl"),
                TemplateSpec(
                    f"{lit_prefix}/findings/_template.md", "lit_finding_template.md.tmpl"
                ),
            )
        )
    if hooks and not local:
        core_templates.append(_HOOK_TEMPLATE)

    empty_dirs: list[str] = []
    if literature:
        empty_dirs.append("goat/literature/archive" if local else "literature/archive")
    if specs:
        empty_dirs.append("goat/tracks/build")
    if literature:
        empty_dirs.append("goat/tracks/survey")
    if briefs:
        empty_dirs.extend(("goat/tracks/lab", "goat/tracks/deliver"))
    empty_dirs.extend(_SHARED_BASE_EMPTY_DIRS)
    return tuple(core_templates), tuple(empty_dirs)


def _capability_snippets(
    *, specs: bool, briefs: bool, literature: bool
) -> dict[str, str]:
    cap_toml = (
        "[capabilities]\n"
        f"specs = {'true' if specs else 'false'}\n"
        f"briefs = {'true' if briefs else 'false'}\n"
        f"literature = {'true' if literature else 'false'}\n\n"
    )
    plan_tracks, log_tracks, lab_tracks = _tracks_for_flags(specs, briefs, literature)
    tracks_toml = (
        "[tracks]\n"
        f"plan_tracks = {json.dumps(plan_tracks, ensure_ascii=True)}\n"
        f"log_tracks = {json.dumps(log_tracks, ensure_ascii=True)}\n"
        f"lab_tracks = {json.dumps(lab_tracks, ensure_ascii=True)}\n\n"
    )
    track_lines: list[str] = []
    if specs:
        track_lines.append(
            "- **Build (`goat/tracks/build/<YYYY-MM-DD>-<slug>/`):** feature track with `plan.md` "
            "and append-only `runs/*.md`."
        )
    if literature:
        track_lines.append(
            "- **Survey (`goat/tracks/survey/<YYYY-MM-DD>-<slug>/`):** log track for literature "
            "reviews and scouting (`topic.md` or `issue.md` plus append-only `steps/*.md`)."
        )
    if briefs:
        track_lines.append(
            "- **Lab (`goat/tracks/lab/<YYYY-MM-DD>-<slug>/`):** experiment track with `plan.md` "
            "and append-only `runs/*.md` recording hypothesis outcomes."
        )
        track_lines.append(
            "- **Deliver (`goat/tracks/deliver/<YYYY-MM-DD>-<slug>/`):** packaging, promotion, "
            "or paper/code release track with `plan.md` and `runs/*.md`."
        )
    track_lines.append(
        "- **Debug (`goat/tracks/debug/<YYYY-MM-DD>-<slug>/`):** bug investigation track "
        "(`issue.md` plus append-only `steps/*.md`)."
    )

    workflow_lines: list[str] = []
    step_num = 1
    if specs:
        workflow_lines.append(
            f"{step_num}. **Build:** write normative contracts under `goat/map/specs/` "
            "(with `## Acceptance Criteria`), track execution in `goat/tracks/build/`, "
            "and verify tests fresh."
        )
        step_num += 1
    if literature:
        workflow_lines.append(
            f"{step_num}. **Survey:** collect verified papers in `literature/sources.bib`, "
            "store PDFs under `literature/archive/<topic>/`, add notes in `literature/findings/`, "
            "and log steps in `goat/tracks/survey/`."
        )
        step_num += 1
    if briefs:
        workflow_lines.append(
            f"{step_num}. **Brief:** write problem statement, RQs, "
            "`## Hypotheses & Kill Criteria`, methodology, and synthesis tables "
            "under `goat/map/briefs/` (and ADRs under `goat/map/adrs/`)."
        )
        step_num += 1
        workflow_lines.append(
            f"{step_num}. **Lab:** create `plan.md`, run a fast smoke test, execute with "
            "commit/seed/config/data snapshots, and close each run with `Plan-SHA:` plus "
            "`Outcome: confirmed`, `disproved`, or `inconclusive`."
        )
        step_num += 1
        workflow_lines.append(
            f"{step_num}. **Deliver:** verify reproducibility, citations, and tests, package "
            "final outputs, and report exact metrics with remaining gaps."
        )
        step_num += 1
    workflow_lines.append(
        f"{step_num}. **Debug:** record symptom and repro in `issue.md`, then append steps in "
        "`steps/*.md` (`repro`, `hypothesis`, `fix`, `verified`, `wontfix`)."
    )

    legend_rows: list[str] = []
    if specs:
        legend_rows.append(
            "| Spec | `goat/map/specs/` | Tracked | Contract | "
            "Normative feature and release contracts. |"
        )
    if briefs:
        legend_rows.append(
            "| Brief | `goat/map/briefs/` | Tracked | Contract | "
            "Problem statement, RQs, hypotheses, kill criteria, and synthesis. |"
        )
    if literature:
        legend_rows.append(
            "| Finding Note | `literature/findings/<citekey>.md` | Tracked | Append/refine | "
            "Structured notes for one paper (flat by citekey). |"
        )
        legend_rows.append(
            "| Bibliography | `literature/sources.bib` | Tracked | Append/refine | "
            "Canonical BibTeX citekeys. |"
        )
        legend_rows.append(
            "| Archive | `literature/archive/<topic>/YYYY_FirstAuthor_ShortTitle.pdf` | Ignored | "
            "Read-only | Original whitepapers/reports (gitignored). |"
        )
    legend_rows.append(
        "| ADR | `goat/map/adrs/YYYY-MM-DD-<slug>.md` | Tracked | Append-only | "
        "Decision, rationale, and consequences (alternatives optional). |"
    )
    legend_rows.append(
        "| RFC | `goat/map/rfcs/{threads,open,promoted,rejected}/` | Tracked | Move-only | "
        "Unapproved ideas (`open/`) and opt-in discussions (`threads/`); folder is status. |"
    )
    if specs:
        legend_rows.append(
            "| Build Track | `goat/tracks/build/<YYYY-MM-DD>-<slug>/` | Tracked | "
            "Append-only runs | Feature `plan.md` + `runs/*.md`. |"
        )
    if literature:
        legend_rows.append(
            "| Survey Track | `goat/tracks/survey/<YYYY-MM-DD>-<slug>/` | Tracked | "
            "Append-only steps | Literature scouting (`topic.md` or `issue.md` + `steps/*.md`). |"
        )
    if briefs:
        legend_rows.append(
            "| Lab Track | `goat/tracks/lab/<YYYY-MM-DD>-<slug>/` | Tracked | Append-only runs | "
            "Experiment `plan.md` + `runs/*.md`. |"
        )
        legend_rows.append(
            "| Deliver Track | `goat/tracks/deliver/<YYYY-MM-DD>-<slug>/` | Tracked | "
            "Append-only runs | Packaging `plan.md` + `runs/*.md`. |"
        )
    legend_rows.append(
        "| Debug Track | `goat/tracks/debug/<YYYY-MM-DD>-<slug>/` | Tracked | Append-only steps | "
        "Bug/fault investigation (`issue.md` + `steps/*.md`). |"
    )

    state_lines: list[str] = []
    if plan_tracks:
        label = ", ".join(f"`{name}`" for name in plan_tracks)
        extra = (
            " Lab runs record `Outcome: confirmed`, `disproved`, or `inconclusive` "
            "(`confirmed`/`disproved` derive `DONE`; `inconclusive` derives `IN_PROGRESS`)."
            if briefs
            else ""
        )
        state_lines.append(
            f"- **Plan tracks ({label}):** `READY`, `BLOCKED`, `IN_PROGRESS`, `STALE`, `DONE`, "
            f"`ERROR`.{extra}"
        )
    log_label = ", ".join(f"`{name}`" for name in log_tracks)
    state_lines.append(
        f"- **Log tracks ({log_label}):** `OPEN`, `INVESTIGATING`, `DONE`, `ERROR`."
    )

    lifecycle_parts: list[str] = []
    if literature:
        lifecycle_parts.append("Survey")
    if briefs:
        lifecycle_parts.extend(("Brief", "Lab (confirmed / disproved / inconclusive)", "Deliver"))
    if specs and not briefs:
        lifecycle_parts.extend(("Spec", "Build"))
    elif specs:
        lifecycle_parts.append("Spec/Build")
    lifecycle_parts.append("Debug")

    boot_parts: list[str] = []
    if specs:
        boot_parts.append("`goat/map/specs/`")
    if briefs:
        boot_parts.append("`goat/map/briefs/`")
    if literature:
        boot_parts.append("`literature/findings/`")
    boot_parts.extend(("`goat/map/adrs/`", "`goat/craft/`"))

    readme_layout: list[str] = [
        "- [AGENTS.md](AGENTS.md): short session-start router for AI agents.",
        "- `goat/`: governance rules, design docs, and derived `goat/tracks/` history.",
    ]
    if literature:
        readme_layout.append(
            "- `literature/`: `sources.bib`, gitignored `archive/<topic>/`, "
            "and flat `findings/` notes."
        )
    readme_layout.append("- `src/`: reusable core modules with smoke/unit tests.")
    if briefs:
        readme_layout.append(
            "- `experiments/`, `scripts/`, `notebooks/`: one-way runners importing `src/`."
        )
    readme_layout.append("- `data/`: immutable `raw/` and reproducible `processed/` (gitignored).")

    return {
        "{{CAPABILITIES_TOML}}": cap_toml,
        "{{TRACKS_TOML}}": tracks_toml,
        "{{TRACK_LINES}}": "\n".join(track_lines),
        "{{WORKFLOW_LINES}}": "\n".join(workflow_lines),
        "{{LEGEND_ROWS}}": "\n".join(legend_rows),
        "{{STATE_LINES}}": "\n".join(state_lines),
        "{{LIFECYCLE_LINE}}": " -> ".join(lifecycle_parts),
        "{{BOOT_ON_DEMAND}}": ", ".join(boot_parts),
        "{{README_LAYOUT}}": "\n".join(readme_layout),
    }


def render_template(
    template_name: str,
    *,
    profile: str = "prod",
    mode: str = "guided",
    reviewer: str | None = None,
    hooks: bool = False,
    capabilities: tuple[str, ...] | None = None,
    protect_branches: tuple[str, ...] = (),
    protect_after_tag: str = "",
) -> str:
    """Load and render a template with profile, capabilities, mode, and reviewer placeholders."""
    specs, briefs, literature = _resolve_capabilities(profile, capabilities)
    if mode not in _VALID_MODES:
        raise ValueError(f"Invalid mode '{mode}': expected one of 'cruise', 'guided', 'strict'.")
    effective_reviewer = ("agent" if mode == "cruise" else "both") if reviewer is None else reviewer
    if effective_reviewer not in _VALID_REVIEWERS:
        raise ValueError(
            f"Invalid reviewer '{effective_reviewer}': expected one of 'human', 'agent', 'both'."
        )

    text = load_template(template_name)
    protected_files = list(_PROTECTED_BY_MODE[mode])
    if hooks:
        protected_files.append(".githooks/*")
    protected_toml = json.dumps(protected_files, ensure_ascii=True)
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
        **_capability_snippets(specs=specs, briefs=briefs, literature=literature),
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
