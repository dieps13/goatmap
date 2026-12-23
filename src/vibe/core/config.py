"""Configuration (vibe.toml) and manifest (.vibe/manifest.json) I/O."""

import json
import re
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path, PurePosixPath
from typing import Literal, TypeGuard, cast

from vibe.core.fs import atomic_write_text, ensure_within_root, read_text_utf8, sha256_file
from vibe.core.models import (
    CLI_NAME,
    CONFIG_FILENAME,
    MANIFEST_FILENAME,
    STATE_DIR,
    ConfigError,
    ConfigNotFoundError,
    SafetyError,
)

DEFAULT_ENABLED_GATES: tuple[str, ...] = (
    "doc-check",
    "safety-scan",
    "floor-guard",
    "config-protection",
    "custom-checks",
)
OPTIONAL_CORE_GATES: tuple[str, ...] = (
    "commit-check",
    "shortcut-debt",
    "spec-freshness",
    "worktree-guard",
    "ci-security",
    "skill-lint",
)
DEFAULT_PROTECTED_CONFIGS: tuple[str, ...] = (CONFIG_FILENAME, ".githooks/*")
DEFAULT_ROUTERS: tuple[str, ...] = (
    "AGENTS.md",
    "RULES.md",
    "INDEX.md",
    "docs/rfcs/README.md",
)
_HEX_DIGITS = frozenset("0123456789abcdefABCDEF")
_ISO_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")

RatchetDirection = Literal["min", "max"]
RatchetTier = Literal["external", "project", "suite"]


@dataclass(frozen=True, slots=True)
class CommandSpec:
    """Declarative external command definition for a verification stage."""

    id: str
    cmd: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class CommandsConfig:
    """Language-agnostic fast and full verification commands from vibe.toml."""

    fast: tuple[CommandSpec, ...] = ()
    full: tuple[CommandSpec, ...] = ()


@dataclass(frozen=True, slots=True)
class PathsConfig:
    """Repository path mappings allowing Vibe to adapt to existing layouts."""

    routers: tuple[str, ...] = DEFAULT_ROUTERS
    decisions_dir: str | None = "docs/decisions"
    specs_dir: str | None = "docs/specs"
    rfcs_dir: str | None = "docs/rfcs"


@dataclass(frozen=True, slots=True)
class RepoConfig:
    """Repository-level governance budgets."""

    router_max_lines: int = 200
    router_max_bytes: int = 20_000


@dataclass(frozen=True, slots=True)
class RatchetRule:
    """Directional threshold ratchet evaluated against git base content."""

    id: str
    file: str
    pattern: str
    direction: RatchetDirection
    tier: RatchetTier = "project"


@dataclass(frozen=True, slots=True)
class ExceptionEntry:
    """Time-bounded waiver for a ratchet rule or floor-guard finding."""

    id: str
    owner: str
    reason: str
    expiry: str


@dataclass(frozen=True, slots=True)
class GatesConfig:
    """Core gate activation, config-protection, and floor-guard rules."""

    enabled: tuple[str, ...] = DEFAULT_ENABLED_GATES
    protected_configs: tuple[str, ...] = DEFAULT_PROTECTED_CONFIGS
    floor_patterns: tuple[str, ...] = ()
    ratchets: tuple[RatchetRule, ...] = ()
    exceptions: tuple[ExceptionEntry, ...] = ()


@dataclass(frozen=True, slots=True)
class VibeConfig:
    """Validated top-level representation of vibe.toml."""

    version: int
    repo: RepoConfig
    paths: PathsConfig
    gates: GatesConfig
    commands: CommandsConfig
    source_path: str = CONFIG_FILENAME


def _is_strict_int(value: object) -> TypeGuard[int]:
    return isinstance(value, int) and not isinstance(value, bool)


def _expect_str_dict(value: object, *, context: str, fix: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise ConfigError(f"Expected table/object for {context}.", fix=fix)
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
            raise ConfigError(
                f"Expected non-empty strings in {context}.",
                fix=fix,
            )
        items.append(item)
    return tuple(items)


def _parse_commands(value: object, *, context: str, fix: str) -> tuple[CommandSpec, ...]:
    if not isinstance(value, list):
        raise ConfigError(f"Expected list of command tables for {context}.", fix=fix)
    raw_items = cast(list[object], value)
    commands: list[CommandSpec] = []
    for idx, entry in enumerate(raw_items):
        table = _expect_str_dict(entry, context=f"{context}[{idx}]", fix=fix)
        cmd_id = table.get("id")
        if not isinstance(cmd_id, str) or not cmd_id.strip() or cmd_id != cmd_id.strip():
            raise ConfigError(
                f"Missing, empty, or padded 'id' in {context}[{idx}].",
                fix=fix,
            )
        cmd_raw = table.get("cmd")
        cmd_parts = _expect_non_empty_str_tuple(
            cmd_raw, context=f"{context}[{idx}].cmd", fix=fix
        )
        if not cmd_parts:
            raise ConfigError(
                f"Command '{cmd_id}' in {context} must have a non-empty 'cmd' list.",
                fix=fix,
            )
        commands.append(CommandSpec(id=cmd_id, cmd=cmd_parts))
    return tuple(commands)


def _parse_repo_section(raw: object, *, fix: str) -> RepoConfig:
    if raw is None:
        return RepoConfig()
    table = _expect_str_dict(raw, context="[repo]", fix=fix)
    max_lines_obj = table.get("router_max_lines", 200)
    max_bytes_obj = table.get("router_max_bytes", 20_000)
    if not _is_strict_int(max_lines_obj) or max_lines_obj <= 0:
        raise ConfigError(
            "Invalid 'repo.router_max_lines': expected positive integer.",
            fix=fix,
        )
    if not _is_strict_int(max_bytes_obj) or max_bytes_obj <= 0:
        raise ConfigError(
            "Invalid 'repo.router_max_bytes': expected positive integer.",
            fix=fix,
        )
    return RepoConfig(router_max_lines=max_lines_obj, router_max_bytes=max_bytes_obj)


def _validate_config_rel_path(
    value: object,
    *,
    context: str,
    fix: str,
    allow_empty: bool,
) -> str | None:
    if not isinstance(value, str):
        raise ConfigError(f"Expected string path for {context}.", fix=fix)
    if allow_empty and value == "":
        return None
    if (
        not value.strip()
        or value != value.strip()
        or any(ord(ch) < 32 or ord(ch) == 127 for ch in value)
        or "\\" in value
        or value == "."
        or Path(value).is_absolute()
        or PurePosixPath(value).is_absolute()
        or ".." in PurePosixPath(value).parts
    ):
        raise ConfigError(
            f"Invalid relative path '{value}' for {context}.",
            fix="Use a normalized POSIX relative path without '..' or backslashes.",
        )
    return value


def _parse_paths_section(raw: object, *, fix: str) -> PathsConfig:
    if raw is None:
        return PathsConfig()
    table = _expect_str_dict(raw, context="[paths]", fix=fix)
    if "routers" in table:
        raw_routers = _expect_non_empty_str_tuple(
            table["routers"], context="paths.routers", fix=fix
        )
        routers: list[str] = []
        for idx, entry in enumerate(raw_routers):
            validated = _validate_config_rel_path(
                entry,
                context=f"paths.routers[{idx}]",
                fix=fix,
                allow_empty=False,
            )
            if validated is not None:
                routers.append(validated)
        routers_tuple = tuple(routers)
    else:
        routers_tuple = DEFAULT_ROUTERS

    decisions_dir = (
        _validate_config_rel_path(
            table["decisions_dir"],
            context="paths.decisions_dir",
            fix=fix,
            allow_empty=True,
        )
        if "decisions_dir" in table
        else "docs/decisions"
    )
    specs_dir = (
        _validate_config_rel_path(
            table["specs_dir"],
            context="paths.specs_dir",
            fix=fix,
            allow_empty=True,
        )
        if "specs_dir" in table
        else "docs/specs"
    )
    rfcs_dir = (
        _validate_config_rel_path(
            table["rfcs_dir"],
            context="paths.rfcs_dir",
            fix=fix,
            allow_empty=True,
        )
        if "rfcs_dir" in table
        else "docs/rfcs"
    )
    return PathsConfig(
        routers=routers_tuple,
        decisions_dir=decisions_dir,
        specs_dir=specs_dir,
        rfcs_dir=rfcs_dir,
    )


def _expect_stripped_str(value: object, *, context: str, fix: str) -> str:
    if (
        not isinstance(value, str)
        or not value.strip()
        or value != value.strip()
        or any(ord(ch) < 32 or ord(ch) == 127 for ch in value)
    ):
        raise ConfigError(
            f"Missing, empty, padded, or control-character string for {context}.",
            fix=fix,
        )
    return value


def _parse_ratchets(value: object, *, fix: str) -> tuple[RatchetRule, ...]:
    if not isinstance(value, list):
        raise ConfigError("Expected list of tables for gates.ratchets.", fix=fix)
    raw_items = cast(list[object], value)
    rules: list[RatchetRule] = []
    seen_ids: set[str] = set()
    for idx, entry in enumerate(raw_items):
        ctx = f"gates.ratchets[{idx}]"
        table = _expect_str_dict(entry, context=ctx, fix=fix)
        rule_id = _expect_stripped_str(table.get("id"), context=f"{ctx}.id", fix=fix)
        if rule_id in seen_ids:
            raise ConfigError(f"Duplicate ratchet id '{rule_id}' in gates.ratchets.", fix=fix)
        seen_ids.add(rule_id)

        validated_file = _validate_config_rel_path(
            table.get("file"),
            context=f"{ctx}.file",
            fix=fix,
            allow_empty=False,
        )
        if validated_file is None:
            raise ConfigError(f"Expected non-empty path for {ctx}.file.", fix=fix)
        is_drive_relative = (
            len(validated_file) >= 2
            and validated_file[0].isalpha()
            and validated_file[1] == ":"
        )
        if validated_file.endswith("/") or is_drive_relative:
            raise ConfigError(
                f"Invalid relative path '{validated_file}' for {ctx}.file.",
                fix=(
                    "Use a normalized POSIX relative file path without drive prefix "
                    "or trailing '/'."
                ),
            )

        raw_pattern = table.get("pattern")
        if not isinstance(raw_pattern, str) or not raw_pattern:
            raise ConfigError(f"Expected non-empty regex string for {ctx}.pattern.", fix=fix)
        try:
            compiled = re.compile(raw_pattern)
        except re.error as exc:
            raise ConfigError(f"Invalid regex for {ctx}.pattern: {exc}", fix=fix) from exc
        if compiled.groups != 1:
            raise ConfigError(
                f"Regex for {ctx}.pattern must contain exactly one capturing group.",
                fix=fix,
            )

        raw_direction = table.get("direction")
        direction: RatchetDirection
        if raw_direction == "min":
            direction = "min"
        elif raw_direction == "max":
            direction = "max"
        else:
            raise ConfigError(
                f"Invalid direction for {ctx}.direction: expected 'min' or 'max'.",
                fix=fix,
            )

        raw_tier = table.get("tier", "project")
        tier: RatchetTier
        if raw_tier == "external":
            tier = "external"
        elif raw_tier == "project":
            tier = "project"
        elif raw_tier == "suite":
            tier = "suite"
        else:
            raise ConfigError(
                f"Invalid tier for {ctx}.tier: expected 'external', 'project', or 'suite'.",
                fix=fix,
            )

        rules.append(
            RatchetRule(
                id=rule_id,
                file=validated_file,
                pattern=raw_pattern,
                direction=direction,
                tier=tier,
            )
        )
    return tuple(rules)


def _parse_exceptions(value: object, *, fix: str) -> tuple[ExceptionEntry, ...]:
    if not isinstance(value, list):
        raise ConfigError("Expected list of tables for gates.exceptions.", fix=fix)
    raw_items = cast(list[object], value)
    entries: list[ExceptionEntry] = []
    seen_ids: set[str] = set()
    for idx, entry in enumerate(raw_items):
        ctx = f"gates.exceptions[{idx}]"
        table = _expect_str_dict(entry, context=ctx, fix=fix)
        exc_id = _expect_stripped_str(table.get("id"), context=f"{ctx}.id", fix=fix)
        if exc_id in seen_ids:
            raise ConfigError(f"Duplicate exception id '{exc_id}' in gates.exceptions.", fix=fix)
        seen_ids.add(exc_id)

        owner = _expect_stripped_str(table.get("owner"), context=f"{ctx}.owner", fix=fix)
        reason = _expect_stripped_str(table.get("reason"), context=f"{ctx}.reason", fix=fix)
        expiry = table.get("expiry")
        if not isinstance(expiry, str) or _ISO_DATE_RE.fullmatch(expiry) is None:
            raise ConfigError(
                f"Invalid expiry for {ctx}.expiry: expected ISO date YYYY-MM-DD.",
                fix=fix,
            )
        try:
            date.fromisoformat(expiry)
        except ValueError as exc:
            raise ConfigError(
                f"Invalid calendar date for {ctx}.expiry: {expiry}.",
                fix=fix,
            ) from exc

        entries.append(
            ExceptionEntry(
                id=exc_id,
                owner=owner,
                reason=reason,
                expiry=expiry,
            )
        )
    return tuple(entries)


def _parse_gates_section(raw: object, *, fix: str) -> GatesConfig:
    if raw is None:
        return GatesConfig()
    table = _expect_str_dict(raw, context="[gates]", fix=fix)
    enabled = (
        _expect_non_empty_str_tuple(table["enabled"], context="gates.enabled", fix=fix)
        if "enabled" in table
        else DEFAULT_ENABLED_GATES
    )
    protected = (
        _expect_non_empty_str_tuple(
            table["protected_configs"],
            context="gates.protected_configs",
            fix=fix,
        )
        if "protected_configs" in table
        else DEFAULT_PROTECTED_CONFIGS
    )
    floor_patterns = (
        _expect_non_empty_str_tuple(
            table["floor_patterns"],
            context="gates.floor_patterns",
            fix=fix,
        )
        if "floor_patterns" in table
        else ()
    )
    ratchets = _parse_ratchets(table["ratchets"], fix=fix) if "ratchets" in table else ()
    exceptions = _parse_exceptions(table["exceptions"], fix=fix) if "exceptions" in table else ()
    return GatesConfig(
        enabled=enabled,
        protected_configs=protected,
        floor_patterns=floor_patterns,
        ratchets=ratchets,
        exceptions=exceptions,
    )


def _parse_commands_section(
    raw: object, *, config_name: str, fix: str
) -> CommandsConfig:
    if raw is None:
        return CommandsConfig()
    table = _expect_str_dict(raw, context="[commands]", fix=fix)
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
    core_gate_ids = frozenset((*DEFAULT_ENABLED_GATES, *OPTIONAL_CORE_GATES))
    for cmd_spec in (*fast_cmds, *full_cmds):
        if cmd_spec.id in core_gate_ids:
            raise ConfigError(
                f"Command id '{cmd_spec.id}' collides with built-in core gate.",
                fix=f"Rename command id '{cmd_spec.id}' in {config_name}.",
            )
        if cmd_spec.id in seen_ids:
            raise ConfigError(
                f"Duplicate command id '{cmd_spec.id}' in [commands].",
                fix=(
                    f"Use unique command IDs across [commands].fast and [commands].full "
                    f"in {config_name}."
                ),
            )
        seen_ids.add(cmd_spec.id)
    return CommandsConfig(fast=fast_cmds, full=full_cmds)


def load_config(repo_root: Path) -> VibeConfig:
    """Load and validate vibe.toml, falling back to .vibe/vibe.toml when root is absent."""
    local_rel = f"{STATE_DIR}/{CONFIG_FILENAME}"
    root_config_path = ensure_within_root(repo_root, repo_root / CONFIG_FILENAME)
    if root_config_path.exists():
        active_rel = CONFIG_FILENAME
        config_path = root_config_path
    else:
        local_config_path = ensure_within_root(repo_root, repo_root / STATE_DIR / CONFIG_FILENAME)
        if not local_config_path.exists():
            raise ConfigNotFoundError(
                f"{CONFIG_FILENAME} not found in {repo_root}",
                fix=f"{CLI_NAME} init",
            )
        active_rel = local_rel
        config_path = local_config_path

    regen_cmd = (
        f"{CLI_NAME} init --local --force"
        if active_rel != CONFIG_FILENAME
        else f"{CLI_NAME} init --force"
    )
    fix_config = f"Fix {active_rel} syntax/schema or regenerate with '{regen_cmd}'."
    if not config_path.is_file():
        raise ConfigError(f"{active_rel} is not a regular file.", fix=fix_config)

    try:
        text = read_text_utf8(
            config_path,
            root=repo_root,
            allow_bom=True,
            refuse_hardlink=True,
        )
    except SafetyError as exc:
        raise ConfigError(exc.message, fix=exc.fix or f"Re-save {active_rel} as UTF-8.") from exc

    try:
        parsed: object = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"Malformed {active_rel}: {exc}", fix=fix_config) from exc

    root_table = _expect_str_dict(parsed, context=active_rel, fix=fix_config)
    version = root_table.get("version")
    if not _is_strict_int(version) or version != 1:
        raise ConfigError(
            f"Invalid 'version' in {active_rel}: expected integer 1.",
            fix=fix_config,
        )

    if "stacks" in root_table:
        raise ConfigError(
            "Legacy '[stacks]' section is not supported.",
            fix=f"Move fast/full commands into '[commands]' in {active_rel}.",
        )

    repo_cfg = _parse_repo_section(root_table.get("repo"), fix=fix_config)
    paths_cfg = _parse_paths_section(root_table.get("paths"), fix=fix_config)
    gates_cfg = _parse_gates_section(root_table.get("gates"), fix=fix_config)
    commands_cfg = _parse_commands_section(
        root_table.get("commands"), config_name=active_rel, fix=fix_config
    )
    return VibeConfig(
        version=version,
        repo=repo_cfg,
        paths=paths_cfg,
        gates=gates_cfg,
        commands=commands_cfg,
        source_path=active_rel,
    )


def _validate_manifest_path(
    repo_root: Path,
    rel_path: str,
    *,
    manifest_rel: str,
    fix: str,
) -> None:
    if (
        not rel_path.strip()
        or "\x00" in rel_path
        or "\\" in rel_path
        or rel_path.endswith("/")
        or rel_path == "."
        or Path(rel_path).is_absolute()
        or PurePosixPath(rel_path).is_absolute()
    ):
        raise ConfigError(
            f"Invalid managed path '{rel_path}' in {manifest_rel}.",
            fix=fix,
        )
    if ".." in PurePosixPath(rel_path).parts:
        raise SafetyError(
            f"Traversal path refused in {manifest_rel}: {rel_path}",
            fix="Use normalized POSIX relative paths without '..' segments.",
        )
    ensure_within_root(repo_root, Path(rel_path))


def load_manifest(repo_root: Path) -> dict[str, str] | None:
    """Load and validate .vibe/manifest.json; return None when absent."""
    manifest_rel = f"{STATE_DIR}/{MANIFEST_FILENAME}"
    fix_manifest = f"Regenerate {manifest_rel} with '{CLI_NAME} init --force'."
    manifest_path = ensure_within_root(repo_root, repo_root / STATE_DIR / MANIFEST_FILENAME)
    if not manifest_path.exists():
        return None
    if not manifest_path.is_file():
        raise ConfigError(f"{manifest_rel} is not a regular file.", fix=fix_manifest)

    try:
        text = read_text_utf8(manifest_path, root=repo_root, allow_bom=True)
    except SafetyError as exc:
        raise ConfigError(exc.message, fix=fix_manifest) from exc

    try:
        parsed: object = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ConfigError(f"Malformed {manifest_rel}: {exc}", fix=fix_manifest) from exc

    root_obj = _expect_str_dict(parsed, context=manifest_rel, fix=fix_manifest)
    schema_version = root_obj.get("schema_version")
    if not _is_strict_int(schema_version) or schema_version != 1:
        raise ConfigError(
            f"Invalid 'schema_version' in {manifest_rel}: expected integer 1.",
            fix=fix_manifest,
        )

    files_table = _expect_str_dict(
        root_obj.get("files"), context=f"{manifest_rel}.files", fix=fix_manifest
    )
    manifest: dict[str, str] = {}
    for rel_path, digest in files_table.items():
        _validate_manifest_path(
            repo_root,
            rel_path,
            manifest_rel=manifest_rel,
            fix=fix_manifest,
        )
        if (
            not isinstance(digest, str)
            or len(digest) != 64
            or any(ch not in _HEX_DIGITS for ch in digest)
        ):
            raise ConfigError(
                f"Invalid SHA-256 digest for '{rel_path}' in {manifest_rel}.",
                fix=fix_manifest,
            )
        manifest[rel_path] = digest.lower()
    return manifest


def write_manifest(repo_root: Path, files: Mapping[str, str]) -> None:
    """Validate and atomically write .vibe/manifest.json under repo_root."""
    manifest_rel = f"{STATE_DIR}/{MANIFEST_FILENAME}"
    manifest_path = ensure_within_root(repo_root, repo_root / STATE_DIR / MANIFEST_FILENAME)
    if manifest_path.exists() and not manifest_path.is_file():
        raise ConfigError(
            f"{manifest_rel} is not a regular file.",
            fix=f"Remove or replace {manifest_rel} with a regular file.",
        )

    normalized: dict[str, str] = {}
    for rel_path, digest in files.items():
        _validate_manifest_path(
            repo_root,
            rel_path,
            manifest_rel=manifest_rel,
            fix="Use non-empty POSIX relative paths without backslashes.",
        )
        if len(digest) != 64 or any(ch not in _HEX_DIGITS for ch in digest):
            raise ConfigError(
                f"Invalid SHA-256 digest for '{rel_path}' in {manifest_rel}.",
                fix="Provide a 64-character hexadecimal SHA-256 digest.",
            )
        normalized[rel_path] = digest.lower()

    payload = {
        "schema_version": 1,
        "files": {key: normalized[key] for key in sorted(normalized)},
    }
    text = json.dumps(payload, indent=2, ensure_ascii=True) + "\n"
    atomic_write_text(manifest_path, text, root=repo_root)


def check_manifest_drift(repo_root: Path, manifest: dict[str, str]) -> list[tuple[str, str]]:
    """Return sorted (rel_path, reason) pairs for missing or modified managed files."""
    drift: list[tuple[str, str]] = []
    for rel_path in sorted(manifest):
        target = ensure_within_root(repo_root, Path(rel_path))
        if not target.exists() or not target.is_file():
            drift.append((rel_path, "missing"))
            continue
        actual_hash = sha256_file(target, root=repo_root)
        if actual_hash != manifest[rel_path].lower():
            drift.append((rel_path, "modified"))
    return drift
