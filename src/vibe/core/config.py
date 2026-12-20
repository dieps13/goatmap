"""Configuration (vibe.toml) and manifest (.vibe/manifest.json) I/O."""

import json
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import TypeGuard, cast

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
DEFAULT_PROTECTED_CONFIGS: tuple[str, ...] = (CONFIG_FILENAME, ".githooks/*")
DEFAULT_KNOWN_STACKS: frozenset[str] = frozenset({"python"})
_HEX_DIGITS = frozenset("0123456789abcdefABCDEF")


@dataclass(frozen=True, slots=True)
class CommandSpec:
    """Declarative external command definition for a stack stage."""

    id: str
    cmd: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class StackConfig:
    """Stack plugin configuration block inside vibe.toml."""

    name: str
    enabled: bool
    fast_commands: tuple[CommandSpec, ...] = ()
    full_commands: tuple[CommandSpec, ...] = ()


@dataclass(frozen=True, slots=True)
class RepoConfig:
    """Repository-level governance budgets."""

    router_max_lines: int = 200
    router_max_bytes: int = 20_000


@dataclass(frozen=True, slots=True)
class GatesConfig:
    """Core gate activation and config-protection rules."""

    enabled: tuple[str, ...] = DEFAULT_ENABLED_GATES
    protected_configs: tuple[str, ...] = DEFAULT_PROTECTED_CONFIGS


@dataclass(frozen=True, slots=True)
class VibeConfig:
    """Validated top-level representation of vibe.toml."""

    version: int
    repo: RepoConfig
    gates: GatesConfig
    stacks: dict[str, StackConfig]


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
        if not isinstance(cmd_id, str) or not cmd_id.strip():
            raise ConfigError(
                f"Missing or empty 'id' in {context}[{idx}].",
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
    return GatesConfig(enabled=enabled, protected_configs=protected)


def _parse_stacks_section(
    raw: object, *, known_stacks: frozenset[str], fix: str
) -> dict[str, StackConfig]:
    if raw is None:
        return {}
    stacks_table = _expect_str_dict(raw, context="[stacks]", fix=fix)
    stacks: dict[str, StackConfig] = {}
    for stack_name, stack_raw in stacks_table.items():
        if stack_name not in known_stacks:
            known_list = ", ".join(sorted(known_stacks))
            raise ConfigError(
                f"Unknown stack '[stacks.{stack_name}]'.",
                fix=f"Use a supported stack ({known_list}) or remove '[stacks.{stack_name}]'.",
            )
        stack_table = _expect_str_dict(
            stack_raw, context=f"[stacks.{stack_name}]", fix=fix
        )
        enabled_obj = stack_table.get("enabled", True)
        if not isinstance(enabled_obj, bool):
            raise ConfigError(
                f"Invalid 'stacks.{stack_name}.enabled': expected boolean.",
                fix=fix,
            )
        fast_cmds = (
            _parse_commands(
                stack_table["fast_commands"],
                context=f"stacks.{stack_name}.fast_commands",
                fix=fix,
            )
            if "fast_commands" in stack_table
            else ()
        )
        full_cmds = (
            _parse_commands(
                stack_table["full_commands"],
                context=f"stacks.{stack_name}.full_commands",
                fix=fix,
            )
            if "full_commands" in stack_table
            else ()
        )
        stacks[stack_name] = StackConfig(
            name=stack_name,
            enabled=enabled_obj,
            fast_commands=fast_cmds,
            full_commands=full_cmds,
        )
    return stacks


def load_config(
    repo_root: Path,
    *,
    known_stacks: frozenset[str] = DEFAULT_KNOWN_STACKS,
) -> VibeConfig:
    """Load and validate vibe.toml from repo_root."""
    fix_config = (
        f"Fix {CONFIG_FILENAME} syntax/schema or regenerate with '{CLI_NAME} init --force'."
    )
    config_path = ensure_within_root(repo_root, repo_root / CONFIG_FILENAME)
    if not config_path.exists():
        raise ConfigNotFoundError(
            f"{CONFIG_FILENAME} not found in {repo_root}",
            fix=f"{CLI_NAME} init",
        )
    if not config_path.is_file():
        raise ConfigError(f"{CONFIG_FILENAME} is not a regular file.", fix=fix_config)

    try:
        text = read_text_utf8(config_path, root=repo_root, allow_bom=True)
    except SafetyError as exc:
        raise ConfigError(exc.message, fix=f"Re-save {CONFIG_FILENAME} as UTF-8.") from exc

    try:
        parsed: object = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"Malformed {CONFIG_FILENAME}: {exc}", fix=fix_config) from exc

    root_table = _expect_str_dict(parsed, context=CONFIG_FILENAME, fix=fix_config)
    version = root_table.get("version")
    if not _is_strict_int(version) or version != 1:
        raise ConfigError(
            f"Invalid 'version' in {CONFIG_FILENAME}: expected integer 1.",
            fix=fix_config,
        )

    repo_cfg = _parse_repo_section(root_table.get("repo"), fix=fix_config)
    gates_cfg = _parse_gates_section(root_table.get("gates"), fix=fix_config)
    stacks_cfg = _parse_stacks_section(
        root_table.get("stacks"),
        known_stacks=known_stacks,
        fix=fix_config,
    )
    return VibeConfig(
        version=version,
        repo=repo_cfg,
        gates=gates_cfg,
        stacks=stacks_cfg,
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
