"""Configuration (goat/config.toml) loading and strict schema validation."""

import math
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, TypeGuard, cast

from goatmap.core.fs import ensure_within_root, read_text_utf8
from goatmap.core.models import (
    CLI_NAME,
    CONFIG_REL_PATH,
    ConfigError,
    ConfigNotFoundError,
    SafetyError,
)

CORE_CHECK_IDS: tuple[str, ...] = (
    "markdown-dag",
    "camp-guard",
    "safety",
    "protected-files",
    "tracks-health",
    "branch-guard",
    "gear-checks",
)
ProfileName = Literal["prod", "lab", "rnd"]
ControlMode = Literal["cruise", "guided", "strict"]
ReviewerKind = Literal["human", "agent", "both"]

_VALID_PROFILES: frozenset[str] = frozenset({"prod", "lab", "rnd"})
_VALID_MODES: frozenset[str] = frozenset({"cruise", "guided", "strict"})
_VALID_REVIEWERS: frozenset[str] = frozenset({"human", "agent", "both"})
_TRACK_NAME_RE = re.compile(r"^[a-z0-9_-]+$")

DEFAULT_PROTECTED_FILES: tuple[str, ...] = (
    CONFIG_REL_PATH,
    "goat/LAWS.md",
    ".githooks/*",
)
DEFAULT_COMMAND_TIMEOUT: float = 300.0
DEFAULT_CAMP_TTL_DAYS: int = 7


@dataclass(frozen=True, slots=True)
class CapabilitiesConfig:
    """Orthogonal domain capabilities enabled for the repository."""

    specs: bool = True
    briefs: bool = False
    literature: bool = False


@dataclass(frozen=True, slots=True)
class TracksConfig:
    """Configured plan-driven, log-driven, and lab tracks."""

    plan_tracks: tuple[str, ...] = ("build",)
    log_tracks: tuple[str, ...] = ("debug",)
    lab_tracks: tuple[str, ...] = ()


def default_capabilities_for_profile(profile: ProfileName) -> CapabilitiesConfig:
    """Return default domain capabilities for the given preset profile."""
    if profile == "lab":
        return CapabilitiesConfig(specs=False, briefs=True, literature=True)
    if profile == "rnd":
        return CapabilitiesConfig(specs=True, briefs=True, literature=True)
    return CapabilitiesConfig(specs=True, briefs=False, literature=False)


def default_tracks_for_capabilities(capabilities: CapabilitiesConfig) -> TracksConfig:
    """Return default goat/tracks/ layout derived from enabled capabilities."""
    plan: list[str] = []
    if capabilities.specs:
        plan.append("build")
    if capabilities.briefs:
        plan.extend(("lab", "deliver"))
    log: list[str] = []
    if capabilities.literature:
        log.append("survey")
    log.append("debug")
    lab: tuple[str, ...] = ("lab",) if capabilities.briefs else ()
    return TracksConfig(
        plan_tracks=tuple(plan),
        log_tracks=tuple(log),
        lab_tracks=lab,
    )


def default_tracks_for_profile(profile: ProfileName) -> TracksConfig:
    """Return default goat/tracks/ layout for the given profile."""
    return default_tracks_for_capabilities(default_capabilities_for_profile(profile))


def default_protected_for_mode(mode: ControlMode) -> tuple[str, ...]:
    """Return default protected file patterns for the given control mode."""
    if mode == "cruise":
        return (CONFIG_REL_PATH, ".githooks/*")
    if mode == "strict":
        return (CONFIG_REL_PATH, "goat/LAWS.md", "goat/TRAIL.md", ".githooks/*")
    return DEFAULT_PROTECTED_FILES


def default_reviewer_for_mode(mode: ControlMode) -> ReviewerKind:
    """Return default reviewer kind for the given control mode."""
    if mode == "cruise":
        return "agent"
    return "both"


@dataclass(frozen=True, slots=True)
class BudgetsConfig:
    """Line and byte budgets for core Markdown router/governance files."""

    agents_max_lines: int = 80
    laws_max_lines: int = 100
    trail_max_lines: int = 120
    legend_max_lines: int = 100
    max_bytes: int = 20_000


@dataclass(frozen=True, slots=True)
class DagConfig:
    """One-way Markdown DAG enforcement settings."""

    enforce: bool = True


@dataclass(frozen=True, slots=True)
class ProtectedConfig:
    """Glob patterns guarding critical config and governance files."""

    files: tuple[str, ...] = DEFAULT_PROTECTED_FILES


@dataclass(frozen=True, slots=True)
class GitConfig:
    """Opt-in branch and tag protection settings."""

    protect_branches: tuple[str, ...] = ()
    protect_after_tag: str = ""


@dataclass(frozen=True, slots=True)
class CampConfig:
    """Whitelist and retention settings for CLI-owned goat/camp/."""

    ttl_days: int = DEFAULT_CAMP_TTL_DAYS


@dataclass(frozen=True, slots=True)
class CommandSpec:
    """Declarative external command definition for a verification stage."""

    id: str
    cmd: tuple[str, ...]
    timeout: float = DEFAULT_COMMAND_TIMEOUT


@dataclass(frozen=True, slots=True)
class CommandsConfig:
    """Language-agnostic fast and full verification commands from goat/config.toml."""

    fast: tuple[CommandSpec, ...] = ()
    full: tuple[CommandSpec, ...] = ()


@dataclass(frozen=True, slots=True)
class GoatMapConfig:
    """Validated top-level representation of goat/config.toml (version = 2)."""

    version: int
    budgets: BudgetsConfig
    dag: DagConfig
    protected: ProtectedConfig
    camp: CampConfig
    commands: CommandsConfig
    source_path: str = CONFIG_REL_PATH
    profile: ProfileName = "prod"
    mode: ControlMode = "guided"
    reviewer: ReviewerKind = "both"
    capabilities: CapabilitiesConfig = field(default_factory=CapabilitiesConfig)
    tracks: TracksConfig = field(default_factory=TracksConfig)
    git: GitConfig = field(default_factory=GitConfig)


_ROOT_KEYS: frozenset[str] = frozenset({
    "version",
    "profile",
    "mode",
    "reviewer",
    "capabilities",
    "budgets",
    "dag",
    "protected",
    "camp",
    "commands",
    "tracks",
    "git",
})
_CAPABILITIES_KEYS: frozenset[str] = frozenset({"specs", "briefs", "literature"})
_BUDGETS_KEYS: frozenset[str] = frozenset({
    "agents_max_lines",
    "laws_max_lines",
    "trail_max_lines",
    "legend_max_lines",
    "max_bytes",
})
_DAG_KEYS: frozenset[str] = frozenset({"enforce"})
_PROTECTED_KEYS: frozenset[str] = frozenset({"files"})
_GIT_KEYS: frozenset[str] = frozenset({"protect_branches", "protect_after_tag"})
_TRACKS_KEYS: frozenset[str] = frozenset({"plan_tracks", "log_tracks", "lab_tracks"})
_CAMP_KEYS: frozenset[str] = frozenset({"ttl_days"})
_COMMANDS_KEYS: frozenset[str] = frozenset({"fast", "full"})
_COMMAND_ENTRY_KEYS: frozenset[str] = frozenset({"id", "cmd", "timeout"})


def _reject_unknown_keys(
    table: dict[str, object],
    allowed: frozenset[str],
    *,
    context: str,
    fix: str,
) -> None:
    unknown = sorted(set(table) - allowed)
    if unknown:
        raise ConfigError(
            f"Unknown key(s) in {context}: {', '.join(unknown)}.",
            fix=fix,
        )


def _is_strict_int(value: object) -> TypeGuard[int]:
    return isinstance(value, int) and not isinstance(value, bool)


def _expect_str_dict(value: object, *, context: str, fix: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise ConfigError(f"Expected table for {context}.", fix=fix)
    raw = cast(dict[object, object], value)
    result: dict[str, object] = {}
    for key, item in raw.items():
        if not isinstance(key, str):
            raise ConfigError(f"Expected string keys in {context}.", fix=fix)
        result[key] = item
    return result


def _expect_non_empty_str_tuple(
    value: object, *, context: str, fix: str
) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise ConfigError(f"Expected list of strings for {context}.", fix=fix)
    raw_items = cast(list[object], value)
    items: list[str] = []
    for item in raw_items:
        if not isinstance(item, str) or not item.strip():
            raise ConfigError(f"Expected non-empty strings in {context}.", fix=fix)
        items.append(item)
    return tuple(items)


def _parse_positive_int(
    table: dict[str, object],
    key: str,
    default: int,
    *,
    section: str,
    fix: str,
) -> int:
    value = table.get(key, default)
    if not _is_strict_int(value) or value <= 0:
        raise ConfigError(
            f"Invalid '{section}.{key}': expected positive integer.",
            fix=fix,
        )
    return value


def _parse_budgets_section(raw: object, *, fix: str) -> BudgetsConfig:
    if raw is None:
        return BudgetsConfig()
    table = _expect_str_dict(raw, context="[budgets]", fix=fix)
    _reject_unknown_keys(table, _BUDGETS_KEYS, context="[budgets]", fix=fix)
    return BudgetsConfig(
        agents_max_lines=_parse_positive_int(
            table, "agents_max_lines", 80, section="budgets", fix=fix
        ),
        laws_max_lines=_parse_positive_int(
            table, "laws_max_lines", 100, section="budgets", fix=fix
        ),
        trail_max_lines=_parse_positive_int(
            table, "trail_max_lines", 120, section="budgets", fix=fix
        ),
        legend_max_lines=_parse_positive_int(
            table, "legend_max_lines", 100, section="budgets", fix=fix
        ),
        max_bytes=_parse_positive_int(
            table, "max_bytes", 20_000, section="budgets", fix=fix
        ),
    )


def _parse_dag_section(raw: object, *, fix: str) -> DagConfig:
    if raw is None:
        return DagConfig()
    table = _expect_str_dict(raw, context="[dag]", fix=fix)
    _reject_unknown_keys(table, _DAG_KEYS, context="[dag]", fix=fix)
    enforce = table.get("enforce", True)
    if not isinstance(enforce, bool):
        raise ConfigError("Invalid 'dag.enforce': expected boolean.", fix=fix)
    return DagConfig(enforce=enforce)


def _parse_protected_section(
    raw: object, *, default_files: tuple[str, ...], fix: str
) -> ProtectedConfig:
    if raw is None:
        return ProtectedConfig(files=default_files)
    table = _expect_str_dict(raw, context="[protected]", fix=fix)
    _reject_unknown_keys(table, _PROTECTED_KEYS, context="[protected]", fix=fix)
    files = (
        _expect_non_empty_str_tuple(table["files"], context="protected.files", fix=fix)
        if "files" in table
        else default_files
    )
    return ProtectedConfig(files=files)


def _has_control_chars(value: str) -> bool:
    return any(ord(ch) < 32 or ord(ch) == 127 for ch in value)


def _parse_git_section(raw: object, *, fix: str) -> GitConfig:
    if raw is None:
        return GitConfig()
    table = _expect_str_dict(raw, context="[git]", fix=fix)
    _reject_unknown_keys(table, _GIT_KEYS, context="[git]", fix=fix)
    protect_branches: tuple[str, ...] = ()
    if "protect_branches" in table:
        raw_branches = _expect_non_empty_str_tuple(
            table["protect_branches"], context="git.protect_branches", fix=fix
        )
        for branch in raw_branches:
            if (
                branch != branch.strip()
                or branch.startswith("-")
                or _has_control_chars(branch)
            ):
                raise ConfigError(
                    f"Invalid branch name '{branch}' in git.protect_branches.",
                    fix=fix,
                )
        protect_branches = raw_branches

    protect_after_tag = ""
    if "protect_after_tag" in table:
        raw_tag = table["protect_after_tag"]
        if not isinstance(raw_tag, str):
            raise ConfigError(
                "Invalid 'git.protect_after_tag': expected string.",
                fix=fix,
            )
        if (
            raw_tag != raw_tag.strip()
            or raw_tag.startswith("-")
            or _has_control_chars(raw_tag)
        ):
            raise ConfigError(
                f"Invalid 'git.protect_after_tag': '{raw_tag}'.",
                fix=fix,
            )
        protect_after_tag = raw_tag

    return GitConfig(
        protect_branches=protect_branches,
        protect_after_tag=protect_after_tag,
    )


def _parse_track_list(
    raw: object, *, context: str, fix: str
) -> tuple[str, ...]:
    tracks = _expect_non_empty_str_tuple(raw, context=context, fix=fix)
    seen: set[str] = set()
    for name in tracks:
        if _TRACK_NAME_RE.match(name) is None:
            raise ConfigError(
                f"Invalid track name '{name}' in {context}: must match ^[a-z0-9_-]+$.",
                fix=fix,
            )
        if name in seen:
            raise ConfigError(
                f"Duplicate track name '{name}' in {context}.",
                fix=fix,
            )
        seen.add(name)
    return tracks


def _parse_capabilities_section(
    raw: object, *, profile: ProfileName, fix: str
) -> CapabilitiesConfig:
    defaults = default_capabilities_for_profile(profile)
    if raw is None:
        return defaults
    table = _expect_str_dict(raw, context="[capabilities]", fix=fix)
    _reject_unknown_keys(table, _CAPABILITIES_KEYS, context="[capabilities]", fix=fix)
    values: dict[str, bool] = {
        "specs": defaults.specs,
        "briefs": defaults.briefs,
        "literature": defaults.literature,
    }
    for key in ("specs", "briefs", "literature"):
        if key in table:
            item = table[key]
            if not isinstance(item, bool):
                raise ConfigError(
                    f"Invalid 'capabilities.{key}': expected boolean.",
                    fix=fix,
                )
            values[key] = item
    return CapabilitiesConfig(
        specs=values["specs"],
        briefs=values["briefs"],
        literature=values["literature"],
    )


def _parse_tracks_section(
    raw: object, *, capabilities: CapabilitiesConfig, fix: str
) -> TracksConfig:
    defaults = default_tracks_for_capabilities(capabilities)
    if raw is None:
        return defaults
    table = _expect_str_dict(raw, context="[tracks]", fix=fix)
    _reject_unknown_keys(table, _TRACKS_KEYS, context="[tracks]", fix=fix)
    plan_tracks = (
        _parse_track_list(table["plan_tracks"], context="tracks.plan_tracks", fix=fix)
        if "plan_tracks" in table
        else defaults.plan_tracks
    )
    log_tracks = (
        _parse_track_list(table["log_tracks"], context="tracks.log_tracks", fix=fix)
        if "log_tracks" in table
        else defaults.log_tracks
    )
    lab_tracks = (
        _parse_track_list(table["lab_tracks"], context="tracks.lab_tracks", fix=fix)
        if "lab_tracks" in table
        else tuple(name for name in defaults.lab_tracks if name in plan_tracks)
    )
    overlap = sorted(set(plan_tracks) & set(log_tracks))
    if overlap:
        raise ConfigError(
            f"Tracks cannot be in both plan_tracks and log_tracks: {', '.join(overlap)}.",
            fix=fix,
        )
    invalid_lab = sorted(set(lab_tracks) - set(plan_tracks))
    if invalid_lab:
        raise ConfigError(
            f"lab_tracks must be a subset of plan_tracks: {', '.join(invalid_lab)}.",
            fix=fix,
        )
    return TracksConfig(
        plan_tracks=plan_tracks,
        log_tracks=log_tracks,
        lab_tracks=lab_tracks,
    )


def _parse_enum(
    value: object,
    *,
    key: str,
    allowed: frozenset[str],
    default: str,
    fix: str,
) -> str:
    if value is None:
        return default
    if not isinstance(value, str) or value not in allowed:
        options = ", ".join(sorted(allowed))
        raise ConfigError(
            f"Invalid '{key}' in {CONFIG_REL_PATH}: expected one of {options}.",
            fix=fix,
        )
    return value


def _parse_camp_section(raw: object, *, fix: str) -> CampConfig:
    if raw is None:
        return CampConfig()
    table = _expect_str_dict(raw, context="[camp]", fix=fix)
    _reject_unknown_keys(table, _CAMP_KEYS, context="[camp]", fix=fix)
    ttl_days = table.get("ttl_days", DEFAULT_CAMP_TTL_DAYS)
    if not _is_strict_int(ttl_days) or ttl_days < 0:
        raise ConfigError(
            "Invalid 'camp.ttl_days': expected non-negative integer.",
            fix=fix,
        )
    return CampConfig(ttl_days=ttl_days)


def _parse_timeout(value: object, *, context: str, fix: str) -> float:
    if value is None:
        return DEFAULT_COMMAND_TIMEOUT
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigError(
            f"Invalid '{context}.timeout': expected positive number of seconds.",
            fix=fix,
        )
    timeout = float(value)
    if not math.isfinite(timeout) or timeout <= 0:
        raise ConfigError(
            f"Invalid '{context}.timeout': expected finite positive number.",
            fix=fix,
        )
    return timeout


def _parse_commands(value: object, *, context: str, fix: str) -> tuple[CommandSpec, ...]:
    if not isinstance(value, list):
        raise ConfigError(f"Expected list of command tables for {context}.", fix=fix)
    raw_items = cast(list[object], value)
    commands: list[CommandSpec] = []
    for idx, entry in enumerate(raw_items):
        entry_ctx = f"{context}[{idx}]"
        table = _expect_str_dict(entry, context=entry_ctx, fix=fix)
        _reject_unknown_keys(table, _COMMAND_ENTRY_KEYS, context=entry_ctx, fix=fix)
        cmd_id = table.get("id")
        if not isinstance(cmd_id, str) or not cmd_id.strip() or cmd_id != cmd_id.strip():
            raise ConfigError(
                f"Missing, empty, or padded 'id' in {entry_ctx}.",
                fix=fix,
            )
        cmd_parts = _expect_non_empty_str_tuple(
            table.get("cmd"), context=f"{entry_ctx}.cmd", fix=fix
        )
        if not cmd_parts:
            raise ConfigError(
                f"Command '{cmd_id}' in {context} must have a non-empty 'cmd' list.",
                fix=fix,
            )
        timeout = _parse_timeout(table.get("timeout"), context=entry_ctx, fix=fix)
        commands.append(CommandSpec(id=cmd_id, cmd=cmd_parts, timeout=timeout))
    return tuple(commands)


def _parse_commands_section(raw: object, *, fix: str) -> CommandsConfig:
    if raw is None:
        return CommandsConfig()
    table = _expect_str_dict(raw, context="[commands]", fix=fix)
    _reject_unknown_keys(table, _COMMANDS_KEYS, context="[commands]", fix=fix)
    fast_cmds = (
        _parse_commands(table["fast"], context="commands.fast", fix=fix)
        if "fast" in table
        else ()
    )
    full_cmds = (
        _parse_commands(table["full"], context="commands.full", fix=fix)
        if "full" in table
        else ()
    )
    seen_ids: set[str] = set()
    core_ids = frozenset(CORE_CHECK_IDS)
    for spec in (*fast_cmds, *full_cmds):
        if spec.id in core_ids:
            raise ConfigError(
                f"Command id '{spec.id}' collides with built-in check.",
                fix=f"Rename command id '{spec.id}' in {CONFIG_REL_PATH}.",
            )
        if spec.id in seen_ids:
            raise ConfigError(
                f"Duplicate command id '{spec.id}' in [commands].",
                fix=(
                    "Use unique command IDs across [commands].fast and [commands].full "
                    f"in {CONFIG_REL_PATH}."
                ),
            )
        seen_ids.add(spec.id)
    return CommandsConfig(fast=fast_cmds, full=full_cmds)


def load_config(repo_root: Path) -> GoatMapConfig:
    """Load and validate goat/config.toml (schema version 2)."""
    config_path = ensure_within_root(repo_root, Path(CONFIG_REL_PATH))
    if not config_path.exists():
        raise ConfigNotFoundError(
            f"{CONFIG_REL_PATH} not found in {repo_root}",
            fix=f"{CLI_NAME} init",
        )
    fix_config = (
        f"Fix {CONFIG_REL_PATH} syntax/schema or regenerate with '{CLI_NAME} init --force'."
    )
    if not config_path.is_file():
        raise ConfigError(f"{CONFIG_REL_PATH} is not a regular file.", fix=fix_config)

    try:
        text = read_text_utf8(
            config_path,
            root=repo_root,
            allow_bom=True,
            refuse_hardlink=True,
        )
    except SafetyError as exc:
        raise ConfigError(
            exc.message,
            fix=exc.fix or f"Re-save {CONFIG_REL_PATH} as UTF-8.",
        ) from exc

    try:
        parsed: object = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"Malformed {CONFIG_REL_PATH}: {exc}", fix=fix_config) from exc

    root_table = _expect_str_dict(parsed, context=CONFIG_REL_PATH, fix=fix_config)
    _reject_unknown_keys(root_table, _ROOT_KEYS, context=CONFIG_REL_PATH, fix=fix_config)
    version = root_table.get("version")
    if not _is_strict_int(version) or version != 2:
        raise ConfigError(
            f"Invalid 'version' in {CONFIG_REL_PATH}: expected integer 2.",
            fix=fix_config,
        )

    profile = cast(
        ProfileName,
        _parse_enum(
            root_table.get("profile"),
            key="profile",
            allowed=_VALID_PROFILES,
            default="prod",
            fix=fix_config,
        ),
    )
    mode = cast(
        ControlMode,
        _parse_enum(
            root_table.get("mode"),
            key="mode",
            allowed=_VALID_MODES,
            default="guided",
            fix=fix_config,
        ),
    )
    reviewer = cast(
        ReviewerKind,
        _parse_enum(
            root_table.get("reviewer"),
            key="reviewer",
            allowed=_VALID_REVIEWERS,
            default=default_reviewer_for_mode(mode),
            fix=fix_config,
        ),
    )
    protected_defaults = default_protected_for_mode(mode)
    capabilities = _parse_capabilities_section(
        root_table.get("capabilities"), profile=profile, fix=fix_config
    )

    return GoatMapConfig(
        version=version,
        budgets=_parse_budgets_section(root_table.get("budgets"), fix=fix_config),
        dag=_parse_dag_section(root_table.get("dag"), fix=fix_config),
        protected=_parse_protected_section(
            root_table.get("protected"),
            default_files=protected_defaults,
            fix=fix_config,
        ),
        camp=_parse_camp_section(root_table.get("camp"), fix=fix_config),
        commands=_parse_commands_section(root_table.get("commands"), fix=fix_config),
        source_path=CONFIG_REL_PATH,
        profile=profile,
        mode=mode,
        reviewer=reviewer,
        capabilities=capabilities,
        tracks=_parse_tracks_section(
            root_table.get("tracks"), capabilities=capabilities, fix=fix_config
        ),
        git=_parse_git_section(root_table.get("git"), fix=fix_config),
    )
