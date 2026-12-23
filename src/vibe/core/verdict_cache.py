"""Rebase-safe git patch-id verdict caching with strict fail-closed invalidation."""

import hashlib
import json
import os
import re
import stat
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TypeGuard, cast

from vibe.core.config import VibeConfig
from vibe.core.fs import atomic_write_text, ensure_within_root, sha256_file
from vibe.core.git_utils import has_head_commit, is_git_repo, validate_git_ref
from vibe.core.models import STATE_DIR, ConfigError, GateResult, GitError, SafetyError, __version__

VERDICT_CACHE_SCHEMA_VERSION = 1
VERDICT_CACHE_SUBDIR = "tmp/verdicts"
_MAX_CACHE_FILE_BYTES = 1024 * 1024

_CHECKS_SUBDIR = "checks"
_MISSING_MARKER = "<missing>"
_EMPTY_DIFF_SENTINEL = "empty"
_HEX40_LOWER_RE = re.compile(r"^[0-9a-f]{40}$")
_HEX64_LOWER_RE = re.compile(r"^[0-9a-f]{64}$")
_DISALLOWED_REPARSE_TAGS = frozenset({
    0xA0000003,  # IO_REPARSE_TAG_MOUNT_POINT (junction)
    0xA000000C,  # IO_REPARSE_TAG_SYMLINK
    0xA000001D,  # IO_REPARSE_TAG_LX_SYMLINK (WSL symlink)
})
_NON_PASS_STATUSES = frozenset({"fail", "error"})


@dataclass(frozen=True, slots=True)
class VerdictKey:
    """Deterministic key components identifying a clean, rebase-safe stage run."""

    cache_key: str
    stage: str
    base_ref: str
    patch_id: str
    config_digest: str
    vibe_version: str


@dataclass(frozen=True, slots=True)
class CachedVerdict:
    """Validated cached passing verdict loaded from .vibe/tmp/verdicts/."""

    schema_version: int
    cache_key: str
    stage: str
    base_ref: str
    patch_id: str
    config_digest: str
    vibe_version: str
    exit_code: int
    created_utc: str
    gates: tuple[dict[str, object], ...]


def _is_strict_int(value: object) -> TypeGuard[int]:
    return isinstance(value, int) and not isinstance(value, bool)


def _canonical_json(payload: object) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _validate_cache_key(cache_key: str) -> None:
    if _HEX64_LOWER_RE.fullmatch(cache_key) is None:
        raise SafetyError(
            f"Invalid verdict cache key: '{cache_key}'.",
            fix="Pass a 64-character lowercase hex SHA-256 cache key.",
        )


def _hash_optional_file(safe_root: Path, rel_path: str) -> str:
    target = ensure_within_root(safe_root, Path(rel_path))
    if not os.path.lexists(target):
        return _MISSING_MARKER
    return sha256_file(target, root=safe_root, refuse_hardlink=True)


def _hash_custom_checks(safe_root: Path) -> list[dict[str, str]]:
    checks_dir = ensure_within_root(safe_root, safe_root / STATE_DIR / _CHECKS_SUBDIR)
    if not os.path.lexists(checks_dir):
        return []
    if not checks_dir.is_dir():
        raise SafetyError(
            f"Custom checks path is not a directory: {checks_dir}",
            fix="Replace .vibe/checks with a regular directory.",
        )

    try:
        entries = sorted(checks_dir.iterdir(), key=lambda entry: entry.name)
    except OSError as exc:
        raise SafetyError(
            f"Cannot list custom checks directory {checks_dir}: {exc}",
            fix="Verify directory permissions for .vibe/checks.",
        ) from exc

    scripts: list[dict[str, str]] = []
    for entry in entries:
        if not entry.name.endswith(".py"):
            continue
        safe_entry = ensure_within_root(safe_root, entry)
        rel = f"{STATE_DIR}/{_CHECKS_SUBDIR}/{entry.name}"
        digest = sha256_file(safe_entry, root=safe_root, refuse_hardlink=True)
        scripts.append({"path": rel, "sha256": digest})
    return scripts


def compute_config_digest(repo_root: Path, config: VibeConfig) -> str:
    """Hash active config files, custom check scripts, and serialized gate/command settings."""
    safe_root = ensure_within_root(repo_root, repo_root)
    payload: dict[str, object] = {
        "source_path": config.source_path,
        "files": {
            "active_config": _hash_optional_file(safe_root, config.source_path),
            "tach.toml": _hash_optional_file(safe_root, "tach.toml"),
            "pyproject.toml": _hash_optional_file(safe_root, "pyproject.toml"),
        },
        "custom_checks": _hash_custom_checks(safe_root),
        "gates": {
            "enabled": list(config.gates.enabled),
            "protected_configs": list(config.gates.protected_configs),
            "floor_patterns": list(config.gates.floor_patterns),
            "ratchets": [
                {
                    "id": rule.id,
                    "file": rule.file,
                    "pattern": rule.pattern,
                    "direction": rule.direction,
                    "tier": rule.tier,
                }
                for rule in config.gates.ratchets
            ],
            "exceptions": [
                {
                    "id": entry.id,
                    "owner": entry.owner,
                    "reason": entry.reason,
                    "expiry": entry.expiry,
                }
                for entry in config.gates.exceptions
            ],
        },
        "commands": {
            "fast": [{"id": cmd.id, "cmd": list(cmd.cmd)} for cmd in config.commands.fast],
            "full": [{"id": cmd.id, "cmd": list(cmd.cmd)} for cmd in config.commands.full],
        },
    }
    return _sha256_text(_canonical_json(payload))


def _run_git_bytes(
    repo_root: Path,
    args: Sequence[str],
    *,
    input_bytes: bytes | None = None,
    timeout: float = 30.0,
) -> subprocess.CompletedProcess[bytes]:
    """Run git without shell=True and return raw stdout/stderr bytes."""
    try:
        if input_bytes is None:
            return subprocess.run(
                ["git", *args],
                cwd=repo_root,
                shell=False,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=timeout,
                check=False,
            )
        return subprocess.run(
            ["git", *args],
            cwd=repo_root,
            shell=False,
            input=input_bytes,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError as exc:
        raise GitError(
            "git executable not found on PATH.",
            fix="Install Git and ensure 'git' is available on PATH.",
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise GitError(
            f"git {' '.join(args)} timed out after {timeout}s.",
            fix="Verify repository health and retry.",
        ) from exc
    except OSError as exc:
        raise GitError(
            f"Failed to execute git in {repo_root}: {exc}",
            fix="Verify repository directory and git installation.",
        ) from exc


def _normalize_diff_hunks_whitespace_strict(raw_diff: bytes) -> str:
    """Hash diff content preserving whitespace while dropping rebase-volatile index/@@ headers."""
    hasher = hashlib.sha256()
    for raw_line in raw_diff.splitlines(keepends=True):
        if raw_line.startswith((b"index ", b"@@ ")):
            continue
        hasher.update(raw_line)
    return hasher.hexdigest()


def compute_patch_id(repo_root: Path, base_ref: str) -> str | None:
    """Compute rebase-safe whitespace-sensitive patch-id digest, or None if unavailable."""
    validate_git_ref(repo_root, base_ref)
    cleaned_base = base_ref.strip()
    diff_proc = _run_git_bytes(
        repo_root,
        [
            "diff",
            "--full-index",
            "--no-ext-diff",
            "--no-textconv",
            "--src-prefix=a/",
            "--dst-prefix=b/",
            "--binary",
            "--no-color",
            f"{cleaned_base}..HEAD",
            "--",
        ],
    )
    if diff_proc.returncode != 0:
        detail = diff_proc.stderr.decode("utf-8", errors="replace").strip() or (
            f"exit code {diff_proc.returncode}"
        )
        raise GitError(
            f"Failed to compute diff for '{cleaned_base}..HEAD': {detail}",
            fix="Verify repository health and --base reference, then retry.",
        )
    if diff_proc.stdout == b"":
        return _EMPTY_DIFF_SENTINEL

    patch_proc = _run_git_bytes(
        repo_root,
        ["patch-id", "--stable"],
        input_bytes=diff_proc.stdout,
    )
    if patch_proc.returncode != 0:
        detail = patch_proc.stderr.decode("utf-8", errors="replace").strip() or (
            f"exit code {patch_proc.returncode}"
        )
        raise GitError(
            f"Failed to compute git patch-id: {detail}",
            fix="Verify git installation and repository integrity.",
        )

    if not patch_proc.stdout.strip():
        return None
    tokens = patch_proc.stdout.decode("ascii", errors="replace").split()
    if not tokens or _HEX40_LOWER_RE.fullmatch(tokens[0]) is None:
        return None
    strict_ws_sha = _normalize_diff_hunks_whitespace_strict(diff_proc.stdout)
    return hashlib.sha256(f"{tokens[0]}:{strict_ws_sha}".encode("ascii")).hexdigest()


def compute_verdict_key(
    repo_root: Path,
    config: VibeConfig,
    *,
    stage: str,
    base_ref: str,
) -> VerdictKey | None:
    """Compute a VerdictKey for a clean git repo with HEAD and base_ref, else None."""
    safe_root = ensure_within_root(repo_root, repo_root)
    if not is_git_repo(safe_root):
        raise GitError(
            "Target directory is not inside a git repository.",
            fix="Run inside a git repository or initialize with 'git init'.",
        )
    validate_git_ref(safe_root, base_ref)
    if not has_head_commit(safe_root):
        return None

    status_proc = _run_git_bytes(safe_root, ["status", "--porcelain", "-z"])
    if status_proc.returncode != 0:
        detail = status_proc.stderr.decode("utf-8", errors="replace").strip() or (
            f"exit code {status_proc.returncode}"
        )
        raise GitError(
            f"Failed to inspect working tree status: {detail}",
            fix="Verify repository health and retry.",
        )
    if status_proc.stdout != b"":
        return None

    cleaned_base = base_ref.strip()
    patch_id = compute_patch_id(safe_root, cleaned_base)
    if patch_id is None:
        return None
    config_digest = compute_config_digest(safe_root, config)
    cache_key = _sha256_text(
        _canonical_json({
            "schema_version": VERDICT_CACHE_SCHEMA_VERSION,
            "stage": stage,
            "base_ref": cleaned_base,
            "patch_id": patch_id,
            "config_digest": config_digest,
            "vibe_version": __version__,
        })
    )
    return VerdictKey(
        cache_key=cache_key,
        stage=stage,
        base_ref=cleaned_base,
        patch_id=patch_id,
        config_digest=config_digest,
        vibe_version=__version__,
    )


def _resolve_cache_entry_path(repo_root: Path, cache_key: str) -> tuple[Path, Path]:
    _validate_cache_key(cache_key)
    safe_root = ensure_within_root(repo_root, repo_root)
    rel_path = Path(STATE_DIR) / Path(VERDICT_CACHE_SUBDIR) / f"{cache_key}.json"
    cache_path = ensure_within_root(safe_root, safe_root / rel_path)
    return safe_root, cache_path


def _check_stat_safety(stat_result: os.stat_result, path: Path) -> None:
    reparse_tag: object = getattr(stat_result, "st_reparse_tag", 0)
    if (
        stat.S_ISLNK(stat_result.st_mode)
        or (isinstance(reparse_tag, int) and reparse_tag in _DISALLOWED_REPARSE_TAGS)
    ):
        raise SafetyError(
            f"Symlink or junction refused: {path}",
            fix="Remove symlinks or junctions under .vibe/tmp/verdicts/.",
        )
    if not stat.S_ISREG(stat_result.st_mode):
        raise SafetyError(
            f"Non-regular verdict cache file refused: {path}",
            fix="Remove non-regular entries under .vibe/tmp/verdicts/.",
        )
    if stat_result.st_nlink > 1:
        raise SafetyError(
            f"Hardlink refused: {path}",
            fix="Replace hardlinked verdict cache files with independent regular files.",
        )


def _read_cache_file_bounded(path: Path, max_bytes: int) -> bytes | None:
    try:
        lstat_res = os.lstat(path)
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise SafetyError(
            f"Cannot inspect verdict cache file {path}: {exc}",
            fix="Check permissions under .vibe/tmp/verdicts/.",
        ) from exc

    _check_stat_safety(lstat_res, path)
    if lstat_res.st_size > max_bytes:
        return None

    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(path, flags)
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise SafetyError(
            f"Cannot open verdict cache file {path}: {exc}",
            fix="Check permissions and remove symlinks under .vibe/tmp/verdicts/.",
        ) from exc

    try:
        fst = os.fstat(fd)
        _check_stat_safety(fst, path)
        if (
            lstat_res.st_ino != 0
            and fst.st_ino != 0
            and (lstat_res.st_dev != fst.st_dev or lstat_res.st_ino != fst.st_ino)
        ):
            raise SafetyError(
                f"Verdict cache file changed during open: {path}",
                fix="Retry when no other process is modifying .vibe/tmp/verdicts/.",
            )
        if fst.st_size > max_bytes:
            return None

        chunks: list[bytes] = []
        total = 0
        limit = max_bytes + 1
        while total < limit:
            chunk = os.read(fd, limit - total)
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
        if total > max_bytes:
            return None
        return b"".join(chunks)
    except SafetyError:
        raise
    except OSError as exc:
        raise SafetyError(
            f"Cannot read verdict cache file {path}: {exc}",
            fix="Check permissions under .vibe/tmp/verdicts/.",
        ) from exc
    finally:
        os.close(fd)


def store_verdict(
    repo_root: Path,
    key: VerdictKey,
    *,
    exit_code: int,
    results: Sequence[GateResult],
) -> Path:
    """Atomically cache a passing (exit 0) verdict under .vibe/tmp/verdicts/."""
    if not _is_strict_int(exit_code) or exit_code != 0:
        raise ConfigError(
            f"Refusing to cache non-passing verdict with exit_code={exit_code!r}.",
            fix="Only cache stage runs that exit with code 0.",
        )
    for result in results:
        if result.status in _NON_PASS_STATUSES:
            raise ConfigError(
                f"Refusing to cache verdict containing {result.status} gate '{result.id}'.",
                fix="Only cache stage runs where no gate failed or errored.",
            )

    safe_root, cache_path = _resolve_cache_entry_path(repo_root, key.cache_key)
    try:
        existing_stat = os.lstat(cache_path)
    except FileNotFoundError:
        existing_stat = None
    except OSError as exc:
        raise SafetyError(
            f"Cannot inspect verdict cache target {cache_path}: {exc}",
            fix="Check directory structure and permissions under .vibe/tmp/verdicts/.",
        ) from exc
    if existing_stat is not None:
        _check_stat_safety(existing_stat, cache_path)

    created_utc = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    payload: dict[str, object] = {
        "schema_version": VERDICT_CACHE_SCHEMA_VERSION,
        "cache_key": key.cache_key,
        "stage": key.stage,
        "base_ref": key.base_ref,
        "patch_id": key.patch_id,
        "config_digest": key.config_digest,
        "vibe_version": key.vibe_version,
        "exit_code": 0,
        "created_utc": created_utc,
        "gates": [result.to_dict() for result in results],
    }
    atomic_write_text(cache_path, _canonical_json(payload) + "\n", root=safe_root)
    return cache_path


def _validate_gates_payload(value: object) -> tuple[dict[str, object], ...] | None:
    if not isinstance(value, list):
        return None
    gates: list[dict[str, object]] = []
    for item in cast(list[object], value):
        if not isinstance(item, dict):
            return None
        raw_gate = cast(dict[object, object], item)
        gate: dict[str, object] = {}
        for k, v in raw_gate.items():
            if not isinstance(k, str):
                return None
            gate[k] = v
        gate_id = gate.get("id")
        status = gate.get("status")
        duration_ms = gate.get("duration_ms")
        findings = gate.get("findings")
        if (
            not isinstance(gate_id, str)
            or not gate_id
            or status not in {"pass", "skip"}
            or not _is_strict_int(duration_ms)
            or duration_ms < 0
            or not isinstance(findings, list)
        ):
            return None
        gates.append(gate)
    return tuple(gates)


def lookup_verdict(repo_root: Path, key: VerdictKey) -> CachedVerdict | None:
    """Return a validated passing CachedVerdict for key, or None on miss or corruption."""
    _safe_root, cache_path = _resolve_cache_entry_path(repo_root, key.cache_key)
    raw = _read_cache_file_bounded(cache_path, _MAX_CACHE_FILE_BYTES)
    if raw is None:
        return None

    try:
        parsed: object = json.loads(raw.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError):
        return None

    if not isinstance(parsed, dict):
        return None
    data = cast(dict[object, object], parsed)
    if not all(isinstance(k, str) for k in data):
        return None
    record = cast(dict[str, object], data)

    schema_version = record.get("schema_version")
    exit_code = record.get("exit_code")
    if (
        not _is_strict_int(schema_version)
        or schema_version != VERDICT_CACHE_SCHEMA_VERSION
        or not _is_strict_int(exit_code)
        or exit_code != 0
    ):
        return None

    expected_fields: tuple[tuple[str, str], ...] = (
        ("cache_key", key.cache_key),
        ("stage", key.stage),
        ("base_ref", key.base_ref),
        ("patch_id", key.patch_id),
        ("config_digest", key.config_digest),
        ("vibe_version", key.vibe_version),
    )
    for field_name, expected_value in expected_fields:
        actual = record.get(field_name)
        if not isinstance(actual, str) or actual != expected_value:
            return None

    created_utc = record.get("created_utc")
    if not isinstance(created_utc, str) or not created_utc.strip():
        return None

    gates = _validate_gates_payload(record.get("gates"))
    if gates is None:
        return None

    return CachedVerdict(
        schema_version=schema_version,
        cache_key=key.cache_key,
        stage=key.stage,
        base_ref=key.base_ref,
        patch_id=key.patch_id,
        config_digest=key.config_digest,
        vibe_version=key.vibe_version,
        exit_code=exit_code,
        created_utc=created_utc,
        gates=gates,
    )
