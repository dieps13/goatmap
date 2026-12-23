"""Scoped immutable Markdown memory vault with safety scanning and recall budgets."""

import codecs
import errno
import hashlib
import os
import re
import stat
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from vibe.core.fs import ensure_within_root
from vibe.core.git_utils import is_git_repo, run_git
from vibe.core.models import STATE_DIR, ConfigError, ExitCode, GitError, SafetyError

MEMORY_DIR = "memory"
MAX_MEMORY_ENTRY_BYTES = 4096
DEFAULT_RECALL_TOKEN_BUDGET = 2000
BYTES_PER_TOKEN = 4
RELEVANCE_FLOOR = 0.25

MemoryScope = Literal["project", "team"]
_SCOPES: tuple[MemoryScope, ...] = ("project", "team")
_REQUIRED_KEYS = ("id", "scope", "created_utc", "tags", "supersedes")

_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_TAG_RE = re.compile(r"^[a-z0-9][a-z0-9._:/-]{0,63}$")
_SLUG_RE = re.compile(r"[a-z0-9]+")
_CREATED_UTC_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z$")
_TOKEN_RE = re.compile(r"[a-z0-9]+")
_FENCE_MARKER_RE = re.compile(r"<<<((?:END_)?VIBE_MEMORY:)")

_DISALLOWED_REPARSE_TAGS = frozenset({
    0xA0000003,  # IO_REPARSE_TAG_MOUNT_POINT (junction)
    0xA000000C,  # IO_REPARSE_TAG_SYMLINK
    0xA000001D,  # IO_REPARSE_TAG_LX_SYMLINK (WSL symlink)
})
_DISALLOWED_BOMS: tuple[tuple[bytes, str], ...] = (
    (codecs.BOM_UTF32_LE, "UTF-32 LE"),
    (codecs.BOM_UTF32_BE, "UTF-32 BE"),
    (codecs.BOM_UTF16_LE, "UTF-16 LE"),
    (codecs.BOM_UTF16_BE, "UTF-16 BE"),
)

_HIDDEN_UNICODE_RE = re.compile(
    r"[\u00ad\u115f\u1160\u180e\u200b-\u200f\u202a-\u202e"
    r"\u2060-\u2064\u2066-\u206f\u3164\ufeff"
    r"\U000e0000-\U000e007f\U000e0100-\U000e01ef]"
)
_SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("secret-aws-key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    (
        "secret-github-token",
        re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9_]{36,}|github_pat_[A-Za-z0-9_]{22,})\b"),
    ),
    ("secret-private-key", re.compile(r"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----")),
    (
        "secret-jwt",
        re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),
    ),
    (
        "secret-api-token",
        re.compile(
            r"\b(?:sk-(?:live|proj|ant)-[A-Za-z0-9_-]{20,}"
            r"|xox[baprs]-[0-9A-Za-z-]{10,}"
            r"|AIza[0-9A-Za-z_-]{35})\b"
        ),
    ),
)

_STOPWORDS = frozenset({
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "but",
    "by",
    "for",
    "from",
    "had",
    "has",
    "have",
    "how",
    "in",
    "is",
    "it",
    "of",
    "on",
    "or",
    "that",
    "the",
    "their",
    "this",
    "to",
    "was",
    "were",
    "what",
    "when",
    "where",
    "which",
    "who",
    "why",
    "will",
    "with",
})


@dataclass(frozen=True, slots=True)
class MemoryEntry:
    """Validated Markdown memory vault entry."""

    id: str
    scope: MemoryScope
    created_utc: str
    tags: tuple[str, ...]
    supersedes: str | None
    body: str
    rel_path: str
    byte_size: int


@dataclass(frozen=True, slots=True)
class MemoryWriteAck:
    """Write acknowledgement omitting raw entry body text."""

    id: str
    scope: MemoryScope
    rel_path: str
    byte_size: int


@dataclass(frozen=True, slots=True)
class MemoryRecallResult:
    """Bounded recall result with nonce fence token and fail-closed issues."""

    entries: tuple[MemoryEntry, ...]
    nonce: str
    truncated: bool
    total_bytes: int
    incomplete_issues: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class MemoryDoctorReport:
    """Health report across both memory scopes without raw secrets or bodies."""

    ok: bool
    issues: tuple[tuple[str, str, str], ...]
    entry_count: int


def _validate_root(repo_root: Path) -> Path:
    safe_root = ensure_within_root(repo_root, repo_root)
    if not safe_root.exists() or not safe_root.is_dir():
        raise ConfigError(
            f"Directory not found or invalid: {repo_root}",
            fix="Pass an existing repository directory.",
        )
    return safe_root


def _validate_scope(scope: str) -> MemoryScope:
    if scope == "project":
        return "project"
    if scope == "team":
        return "team"
    raise ConfigError(
        f"Invalid memory scope: {scope!r}.",
        fix="Use scope 'project' or 'team'.",
    )


_WIN_RESERVED_NAMES = frozenset(
    {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }
)


def _validate_entry_id(entry_id: str) -> str:
    if (
        not entry_id
        or ".." in entry_id
        or "/" in entry_id
        or "\\" in entry_id
        or ":" in entry_id
        or entry_id.endswith(".")
        or entry_id.split(".", 1)[0].upper() in _WIN_RESERVED_NAMES
        or any(ord(ch) < 32 or ord(ch) == 127 for ch in entry_id)
    ):
        raise SafetyError(
            f"Unsafe memory entry ID refused: {entry_id!r}.",
            fix="Use a plain memory entry ID without path separators or '..'.",
        )
    if _ID_RE.fullmatch(entry_id) is None:
        raise ConfigError(
            f"Invalid memory entry ID format: {entry_id!r}.",
            fix="Use an ASCII ID matching ^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$.",
        )
    return entry_id


def _is_disallowed_reparse(stat_result: os.stat_result) -> bool:
    reparse_tag: object = getattr(stat_result, "st_reparse_tag", 0)
    return isinstance(reparse_tag, int) and reparse_tag in _DISALLOWED_REPARSE_TAGS


def _scan_safety_issues(text: str) -> list[tuple[str, str]]:
    issues: list[tuple[str, str]] = []
    if _HIDDEN_UNICODE_RE.search(text) is not None:
        issues.append(
            (
                "hidden-unicode",
                "Hidden or bidirectional Unicode control character detected.",
            )
        )
    for rule_id, pattern in _SECRET_PATTERNS:
        if pattern.search(text) is not None:
            issues.append((rule_id, "Potential credential or secret detected."))
    return issues


def _check_project_gitignore(
    safe_root: Path,
    *,
    probe_rel: str | None = None,
) -> tuple[str, str, str] | None:
    if not is_git_repo(safe_root):
        raise GitError(
            "Target directory is not inside a git repository.",
            fix="Run inside a git repository or initialize with 'git init'.",
        )
    project_rel = f"{STATE_DIR}/{MEMORY_DIR}/project"
    tracked_proc = run_git(safe_root, ["ls-files", "-z", "--", project_rel])
    if tracked_proc.returncode != 0:
        detail = tracked_proc.stderr.strip() or f"exit code {tracked_proc.returncode}"
        raise GitError(
            f"Failed to check tracked files under project memory: {detail}",
            fix="Verify repository health and retry.",
        )
    if tracked_proc.stdout.strip("\0"):
        return (
            "memory-project-unignored",
            f"{project_rel}/",
            "Project memory directory contains git-tracked file(s).",
        )

    targets: list[str] = []
    if probe_rel is not None:
        targets.append(probe_rel)
    else:
        project_dir = safe_root / STATE_DIR / MEMORY_DIR / "project"
        if project_dir.is_dir():
            for child in sorted(project_dir.iterdir(), key=lambda p: p.name):
                if child.suffix.lower() == ".md":
                    targets.append(f"{project_rel}/{child.name}")
        if not targets:
            targets.append(f"{project_rel}/probe.md")

    for target in targets:
        proc = run_git(safe_root, ["check-ignore", "-q", "--", target])
        if proc.returncode == 0:
            continue
        if proc.returncode == 1:
            return (
                "memory-project-unignored",
                target,
                "Project memory path is not ignored by git.",
            )
        detail = proc.stderr.strip() or f"exit code {proc.returncode}"
        raise GitError(
            f"Failed to verify .gitignore coverage for project memory: {detail}",
            fix="Verify repository health and .gitignore syntax, then retry.",
        )
    return None


def _normalize_tags_for_write(tags: Sequence[str]) -> tuple[str, ...]:
    normalized: list[str] = []
    seen: set[str] = set()
    for raw_tag in tags:
        safety = _scan_safety_issues(raw_tag)
        if safety:
            rule, message = safety[0]
            raise ConfigError(
                f"Memory tag rejected ({rule}): {message}",
                fix="Remove secrets and hidden or bidirectional Unicode characters from tags.",
                exit_code=ExitCode.FAIL,
            )
        cleaned = raw_tag.strip().lower()
        if _TAG_RE.fullmatch(cleaned) is None:
            raise ConfigError(
                "Invalid memory tag format.",
                fix="Use lowercase ASCII tokens matching ^[a-z0-9][a-z0-9._:/-]{0,63}$.",
                exit_code=ExitCode.FAIL,
            )
        if cleaned not in seen:
            seen.add(cleaned)
            normalized.append(cleaned)
    return tuple(sorted(normalized))


def _make_slug(tags: tuple[str, ...], body: str) -> str:
    _ = body
    if not tags:
        return "note"
    parts = _SLUG_RE.findall(tags[0].lower())
    if not parts:
        return "note"
    slug = "-".join(parts)[:32].strip("-")
    return slug or "note"


def _make_entry_id(
    scope: MemoryScope,
    now: datetime,
    tags: tuple[str, ...],
    body: str,
) -> str:
    stamp = now.strftime("%Y%m%dT%H%M%S%fZ")
    slug = _make_slug(tags, body)
    digest = hashlib.sha256(
        f"{scope}\n{stamp}\n{','.join(tags)}\n{body}".encode()
    ).hexdigest()[:6]
    return f"{stamp}-{slug}-{digest}"


def _format_entry_content(
    entry_id: str,
    scope: MemoryScope,
    created_utc: str,
    tags: tuple[str, ...],
    supersedes: str | None,
    body: str,
) -> str:
    tags_line = ", ".join(tags)
    supersedes_line = supersedes if supersedes is not None else "none"
    return (
        "---\n"
        f"id: {entry_id}\n"
        f"scope: {scope}\n"
        f"created_utc: {created_utc}\n"
        f"tags: {tags_line}\n"
        f"supersedes: {supersedes_line}\n"
        "---\n"
        "\n"
        f"{body}\n"
    )


def _decode_strict_utf8(raw: bytes, safe_path: Path) -> str:
    for bom, label in _DISALLOWED_BOMS:
        if raw.startswith(bom):
            raise SafetyError(
                f"Unsupported {label} encoding in {safe_path}",
                fix="Re-save the memory entry as UTF-8 without UTF-16/UTF-32 BOM.",
            )
    try:
        return raw.decode("utf-8")
    except UnicodeError as exc:
        raise SafetyError(
            f"Invalid UTF-8 content in {safe_path}: {exc}",
            fix="Re-save the memory entry using valid UTF-8 encoding.",
        ) from exc


def _read_entry_bounded(
    safe_root: Path,
    entry_path: Path,
) -> tuple[str | None, int, bool]:
    """Read regular non-linked entry up to MAX_MEMORY_ENTRY_BYTES + 1 via one fd."""
    safe_file = ensure_within_root(safe_root, entry_path)
    try:
        lstat_res = os.lstat(safe_file)
    except OSError as exc:
        raise SafetyError(
            f"Cannot inspect memory entry metadata for {safe_file}: {exc}",
            fix="Check directory permissions and remove broken links.",
        ) from exc
    if stat.S_ISLNK(lstat_res.st_mode) or _is_disallowed_reparse(lstat_res):
        raise SafetyError(
            f"Symlink or junction refused: {safe_file}",
            fix="Replace symlinks or directory junctions with regular files.",
        )
    if not stat.S_ISREG(lstat_res.st_mode):
        raise SafetyError(
            f"Non-regular file refused: {safe_file}",
            fix="Store memory entries as regular Markdown files.",
        )
    if lstat_res.st_nlink > 1:
        raise SafetyError(
            f"Hardlink refused: {safe_file}",
            fix="Replace hardlinked memory files with independent regular files.",
        )

    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    try:
        fd = os.open(safe_file, flags)
    except OSError as exc:
        if exc.errno == errno.ELOOP:
            raise SafetyError(
                f"Symlink refused: {safe_file}",
                fix="Replace symlinks with regular files.",
            ) from exc
        raise SafetyError(
            f"Cannot open memory entry {safe_file}: {exc}",
            fix="Verify the file exists and is readable.",
        ) from exc

    try:
        fstat_res = os.fstat(fd)
        if stat.S_ISLNK(fstat_res.st_mode) or _is_disallowed_reparse(fstat_res):
            raise SafetyError(
                f"Symlink or junction refused: {safe_file}",
                fix="Replace symlinks or directory junctions with regular files.",
            )
        if not stat.S_ISREG(fstat_res.st_mode):
            raise SafetyError(
                f"Non-regular file refused: {safe_file}",
                fix="Store memory entries as regular Markdown files.",
            )
        if fstat_res.st_nlink > 1:
            raise SafetyError(
                f"Hardlink refused: {safe_file}",
                fix="Replace hardlinked memory files with independent regular files.",
            )
        if (
            lstat_res.st_ino != 0
            and (lstat_res.st_dev, lstat_res.st_ino) != (fstat_res.st_dev, fstat_res.st_ino)
        ):
            raise SafetyError(
                f"Memory entry changed during read: {safe_file}",
                fix="Retry when the file is not being modified concurrently.",
            )
        if fstat_res.st_size > MAX_MEMORY_ENTRY_BYTES:
            return None, int(fstat_res.st_size), True

        limit = MAX_MEMORY_ENTRY_BYTES + 1
        chunks: list[bytes] = []
        total = 0
        while total < limit:
            chunk = os.read(fd, limit - total)
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
        raw = b"".join(chunks)
    except SafetyError:
        raise
    except OSError as exc:
        raise SafetyError(
            f"Cannot read memory entry {safe_file}: {exc}",
            fix="Verify the file is readable and retry.",
        ) from exc
    finally:
        os.close(fd)

    if len(raw) > MAX_MEMORY_ENTRY_BYTES:
        return None, len(raw), True

    text = _decode_strict_utf8(raw, safe_file)
    return text, len(raw), False


def _is_valid_created_utc(value: str) -> bool:
    if _CREATED_UTC_RE.fullmatch(value) is None:
        return False
    try:
        datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError:
        return False
    return True


def _parse_entry(
    text: str,
    *,
    expected_scope: MemoryScope,
    expected_stem: str,
    rel_path: str,
    byte_size: int,
) -> tuple[MemoryEntry | None, list[tuple[str, str]]]:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = normalized.split("\n")
    if len(lines) < 3 or lines[0] != "---":
        return None, [("memory-malformed", "Missing opening frontmatter delimiter.")]

    end_idx: int | None = None
    for idx in range(1, len(lines)):
        if lines[idx] == "---":
            end_idx = idx
            break
    if end_idx is None:
        return None, [("memory-malformed", "Missing closing frontmatter delimiter.")]

    fields: dict[str, str] = {}
    for line in lines[1:end_idx]:
        raw_key, sep, raw_val = line.partition(":")
        if not sep:
            return None, [("memory-malformed", "Malformed frontmatter line.")]
        if raw_key != raw_key.strip() or not raw_key:
            return None, [("memory-malformed", "Invalid frontmatter key syntax.")]
        if raw_key not in _REQUIRED_KEYS:
            return None, [("memory-malformed", f"Unknown frontmatter key '{raw_key}'.")]
        if raw_key in fields:
            return None, [("memory-malformed", f"Duplicate frontmatter key '{raw_key}'.")]
        fields[raw_key] = raw_val.strip()

    missing = [key for key in _REQUIRED_KEYS if key not in fields]
    if missing:
        return None, [
            ("memory-malformed", f"Missing required frontmatter key '{missing[0]}'.")
        ]

    entry_id = fields["id"]
    if (
        ".." in entry_id
        or "/" in entry_id
        or "\\" in entry_id
        or ":" in entry_id
        or _ID_RE.fullmatch(entry_id) is None
    ):
        return None, [("memory-malformed", "Invalid frontmatter 'id' value.")]
    if entry_id != expected_stem:
        return None, [("memory-malformed", "Frontmatter 'id' does not match filename.")]

    scope_val = fields["scope"]
    if scope_val != expected_scope:
        return None, [("memory-malformed", "Frontmatter 'scope' does not match directory.")]

    created_utc = fields["created_utc"]
    if not _is_valid_created_utc(created_utc):
        return None, [("memory-malformed", "Invalid ISO-8601 UTC 'created_utc' value.")]

    raw_tags = fields["tags"]
    parsed_tags: list[str] = []
    if raw_tags:
        for piece in raw_tags.split(","):
            tag = piece.strip()
            if _TAG_RE.fullmatch(tag) is None:
                return None, [("memory-malformed", "Invalid token in frontmatter 'tags'.")]
            parsed_tags.append(tag)

    raw_supersedes = fields["supersedes"]
    supersedes: str | None
    if raw_supersedes == "none":
        supersedes = None
    else:
        if (
            ".." in raw_supersedes
            or "/" in raw_supersedes
            or "\\" in raw_supersedes
            or ":" in raw_supersedes
            or _ID_RE.fullmatch(raw_supersedes) is None
        ):
            return None, [("memory-malformed", "Invalid frontmatter 'supersedes' value.")]
        supersedes = raw_supersedes

    body_lines = lines[end_idx + 1 :]
    if body_lines and body_lines[0] == "":
        body_lines = body_lines[1:]
    if body_lines and body_lines[-1] == "":
        body_lines = body_lines[:-1]
    body = "\n".join(body_lines)
    if not body.strip():
        return None, [("memory-malformed", "Memory entry body is empty.")]

    return (
        MemoryEntry(
            id=entry_id,
            scope=expected_scope,
            created_utc=created_utc,
            tags=tuple(parsed_tags),
            supersedes=supersedes,
            body=body,
            rel_path=rel_path,
            byte_size=byte_size,
        ),
        [],
    )


def _write_create_only(safe_root: Path, target: Path, payload: bytes) -> None:
    safe_target = ensure_within_root(safe_root, target)
    flags = (
        os.O_WRONLY
        | os.O_CREAT
        | os.O_EXCL
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_BINARY", 0)
    )
    try:
        fd = os.open(safe_target, flags, 0o600)
    except FileExistsError as exc:
        raise ConfigError(
            f"Memory entry already exists: {safe_target.stem}",
            fix="Memory entries are immutable; create a new entry or use supersede.",
        ) from exc
    except OSError as exc:
        if exc.errno == errno.ELOOP:
            raise SafetyError(
                f"Symlink refused: {safe_target}",
                fix="Replace symlinks with regular files.",
            ) from exc
        raise SafetyError(
            f"Cannot create memory entry {safe_target}: {exc}",
            fix="Verify directory permissions and retry.",
        ) from exc

    wrote_ok = False
    try:
        fstat_res = os.fstat(fd)
        if not stat.S_ISREG(fstat_res.st_mode) or fstat_res.st_nlink > 1:
            raise SafetyError(
                f"Unsafe target file created at {safe_target}",
                fix="Replace non-regular or linked targets with regular directories.",
            )
        view = memoryview(payload)
        offset = 0
        while offset < len(view):
            written = os.write(fd, view[offset:])
            if written <= 0:
                raise OSError("Short write returned zero bytes.")
            offset += written
        wrote_ok = True
    except SafetyError:
        raise
    except OSError as exc:
        raise SafetyError(
            f"Failed to write memory entry {safe_target}: {exc}",
            fix="Verify disk space and permissions, then retry.",
        ) from exc
    finally:
        os.close(fd)
        if not wrote_ok:
            safe_target.unlink(missing_ok=True)


def _write_entry(
    safe_root: Path,
    scope: MemoryScope,
    body: str,
    *,
    tags: Sequence[str],
    supersedes: str | None,
) -> MemoryWriteAck:
    scope_rel = Path(STATE_DIR) / MEMORY_DIR / scope
    safe_scope = ensure_within_root(safe_root, scope_rel)
    if os.path.lexists(safe_scope) and not safe_scope.is_dir():
        raise SafetyError(
            f"Memory scope path is not a directory: {safe_scope}",
            fix=f"Ensure '{STATE_DIR}/{MEMORY_DIR}/{scope}' is a regular directory.",
        )

    if scope == "project":
        ignore_issue = _check_project_gitignore(safe_root)
        if ignore_issue is not None:
            _rule, _path, message = ignore_issue
            raise ConfigError(
                message,
                fix=f"Add '{STATE_DIR}/{MEMORY_DIR}/project/' to .gitignore before writing.",
                exit_code=ExitCode.FAIL,
            )

    body_safety = _scan_safety_issues(body)
    if body_safety:
        rule, message = body_safety[0]
        raise ConfigError(
            f"Memory entry rejected ({rule}): {message}",
            fix="Remove secrets and hidden or bidirectional Unicode characters.",
            exit_code=ExitCode.FAIL,
        )

    norm_tags = _normalize_tags_for_write(tags)
    body_clean = body.replace("\r\n", "\n").replace("\r", "\n").strip("\n")
    if not body_clean.strip():
        raise ConfigError(
            "Memory entry body must not be empty.",
            fix="Provide non-empty Markdown content.",
            exit_code=ExitCode.FAIL,
        )

    now = datetime.now(UTC)
    created_utc = now.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    entry_id = _make_entry_id(scope, now, norm_tags, body_clean)
    content = _format_entry_content(
        entry_id,
        scope,
        created_utc,
        norm_tags,
        supersedes,
        body_clean,
    )
    payload = content.encode("utf-8")
    if len(payload) > MAX_MEMORY_ENTRY_BYTES:
        raise ConfigError(
            f"Memory entry exceeds {MAX_MEMORY_ENTRY_BYTES} UTF-8 bytes ({len(payload)} bytes).",
            fix=f"Shorten content so total entry size is at most {MAX_MEMORY_ENTRY_BYTES} bytes.",
            exit_code=ExitCode.FAIL,
        )

    try:
        safe_scope.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise SafetyError(
            f"Cannot create memory directory {safe_scope}: {exc}",
            fix="Verify directory permissions and retry.",
        ) from exc

    safe_scope = ensure_within_root(safe_root, scope_rel)
    rel_path = f"{STATE_DIR}/{MEMORY_DIR}/{scope}/{entry_id}.md"
    if scope == "project":
        entry_ignore_issue = _check_project_gitignore(safe_root, probe_rel=rel_path)
        if entry_ignore_issue is not None:
            raise ConfigError(
                entry_ignore_issue[2],
                fix=f"Add '{STATE_DIR}/{MEMORY_DIR}/project/' to .gitignore or .vibe/.gitignore.",
                exit_code=ExitCode.FAIL,
            )
    _write_create_only(safe_root, safe_scope / f"{entry_id}.md", payload)
    return MemoryWriteAck(
        id=entry_id,
        scope=scope,
        rel_path=rel_path,
        byte_size=len(payload),
    )


def _locate_entry(safe_root: Path, entry_id: str) -> tuple[MemoryScope, Path, str]:
    found: list[tuple[MemoryScope, Path, str]] = []
    for scope in _SCOPES:
        scope_dir = ensure_within_root(safe_root, Path(STATE_DIR) / MEMORY_DIR / scope)
        if not os.path.lexists(scope_dir):
            continue
        if not scope_dir.is_dir():
            raise SafetyError(
                f"Memory scope path is not a directory: {scope_dir}",
                fix=f"Ensure '{STATE_DIR}/{MEMORY_DIR}/{scope}' is a regular directory.",
            )
        candidate = ensure_within_root(safe_root, scope_dir / f"{entry_id}.md")
        if os.path.lexists(candidate):
            rel_path = f"{STATE_DIR}/{MEMORY_DIR}/{scope}/{entry_id}.md"
            found.append((scope, candidate, rel_path))
    if not found:
        raise ConfigError(
            f"Memory entry not found: {entry_id}",
            fix="Check the entry ID or inspect available notes with recall/doctor.",
        )
    if len(found) > 1:
        raise ConfigError(
            f"Ambiguous memory entry ID exists in multiple scopes: {entry_id}",
            fix="Remove the duplicate entry from one scope so IDs remain unique.",
        )
    return found[0]


def _load_validated_entry(
    safe_root: Path,
    scope: MemoryScope,
    entry_path: Path,
    rel_path: str,
    entry_id: str,
) -> MemoryEntry:
    text, byte_size, oversized = _read_entry_bounded(safe_root, entry_path)
    if oversized or text is None:
        raise ConfigError(
            f"Memory entry exceeds {MAX_MEMORY_ENTRY_BYTES} bytes: {rel_path}",
            fix="Inspect or remove the oversized entry before superseding or reading history.",
        )
    safety = _scan_safety_issues(text)
    if safety:
        rule, message = safety[0]
        raise ConfigError(
            f"Memory entry failed safety scan ({rule}) in {rel_path}: {message}",
            fix="Remove secrets and hidden or bidirectional Unicode characters.",
        )
    entry, parse_issues = _parse_entry(
        text,
        expected_scope=scope,
        expected_stem=entry_id,
        rel_path=rel_path,
        byte_size=byte_size,
    )
    if entry is None:
        rule, message = parse_issues[0]
        raise ConfigError(
            f"Memory entry is invalid ({rule}) in {rel_path}: {message}",
            fix="Repair or remove the malformed entry and run memory doctor.",
        )
    return entry


def add_memory(
    repo_root: Path,
    scope: MemoryScope,
    body: str,
    *,
    tags: Sequence[str] = (),
) -> MemoryWriteAck:
    """Create a new immutable Markdown entry in the project or team memory scope."""
    valid_scope = _validate_scope(scope)
    safe_root = _validate_root(repo_root)
    return _write_entry(safe_root, valid_scope, body, tags=tags, supersedes=None)


def supersede_memory(
    repo_root: Path,
    old_id: str,
    body: str,
    *,
    tags: Sequence[str] = (),
) -> MemoryWriteAck:
    """Create a new immutable entry superseding an existing entry in the same scope."""
    valid_id = _validate_entry_id(old_id)
    safe_root = _validate_root(repo_root)
    target_scope, target_path, rel_path = _locate_entry(safe_root, valid_id)
    target = _load_validated_entry(safe_root, target_scope, target_path, rel_path, valid_id)
    return _write_entry(safe_root, target.scope, body, tags=tags, supersedes=target.id)


def memory_history(repo_root: Path, entry_id: str) -> list[MemoryEntry]:
    """Walk supersedes chain from head entry to root with cycle and link checks."""
    valid_id = _validate_entry_id(entry_id)
    safe_root = _validate_root(repo_root)
    scope, first_path, first_rel = _locate_entry(safe_root, valid_id)
    scope_dir = ensure_within_root(safe_root, Path(STATE_DIR) / MEMORY_DIR / scope)

    chain: list[MemoryEntry] = []
    visited: set[str] = set()
    current_id = valid_id
    current_path = first_path
    current_rel = first_rel

    while True:
        if current_id in visited:
            raise ConfigError(
                f"Cyclic memory supersedes chain detected at '{current_id}'.",
                fix="Repair or remove the cyclic memory entry.",
            )
        visited.add(current_id)
        if not os.path.lexists(current_path):
            raise ConfigError(
                f"Broken memory supersedes link: target '{current_id}' not found.",
                fix="Ensure the referenced entry exists in the same scope.",
            )
        entry = _load_validated_entry(safe_root, scope, current_path, current_rel, current_id)
        chain.append(entry)
        next_id = entry.supersedes
        if next_id is None:
            break
        valid_next = _validate_entry_id(next_id)
        current_id = valid_next
        current_path = ensure_within_root(safe_root, scope_dir / f"{valid_next}.md")
        current_rel = f"{STATE_DIR}/{MEMORY_DIR}/{scope}/{valid_next}.md"
    return chain


def _scan_scope(
    safe_root: Path,
    scope: MemoryScope,
) -> tuple[dict[str, MemoryEntry], list[tuple[str, str, str]], int]:
    scope_dir = ensure_within_root(safe_root, Path(STATE_DIR) / MEMORY_DIR / scope)
    if not os.path.lexists(scope_dir):
        return {}, [], 0
    if not scope_dir.is_dir():
        raise SafetyError(
            f"Memory scope path is not a directory: {scope_dir}",
            fix=f"Ensure '{STATE_DIR}/{MEMORY_DIR}/{scope}' is a regular directory.",
        )

    valid: dict[str, MemoryEntry] = {}
    issues: list[tuple[str, str, str]] = []
    entry_count = 0

    try:
        with os.scandir(scope_dir) as it:
            dir_entries = sorted(it, key=lambda item: item.name)
    except OSError as exc:
        raise SafetyError(
            f"Cannot list memory directory {scope_dir}: {exc}",
            fix="Check directory permissions and retry.",
        ) from exc

    for dir_entry in dir_entries:
        if not dir_entry.name.lower().endswith(".md"):
            continue
        entry_count += 1
        rel_path = f"{STATE_DIR}/{MEMORY_DIR}/{scope}/{dir_entry.name}"
        entry_path = ensure_within_root(safe_root, scope_dir / dir_entry.name)
        stem = dir_entry.name[:-3]
        text, byte_size, oversized = _read_entry_bounded(safe_root, entry_path)
        if oversized or text is None:
            issues.append(
                (
                    "memory-oversized",
                    rel_path,
                    f"Entry exceeds {MAX_MEMORY_ENTRY_BYTES} UTF-8 bytes ({byte_size} bytes).",
                )
            )
            continue

        safety = _scan_safety_issues(text)
        if safety:
            for rule, message in safety:
                issues.append((rule, rel_path, message))
            continue

        if _ID_RE.fullmatch(stem) is None or ".." in stem:
            issues.append(
                ("memory-malformed", rel_path, "Entry filename is not a valid memory ID.")
            )
            continue

        entry, parse_issues = _parse_entry(
            text,
            expected_scope=scope,
            expected_stem=stem,
            rel_path=rel_path,
            byte_size=byte_size,
        )
        if entry is None:
            for rule, message in parse_issues:
                issues.append((rule, rel_path, message))
            continue
        valid[entry.id] = entry
    return valid, issues, entry_count


def _analyze_links(
    valid_by_id: dict[str, MemoryEntry],
    other_scope_ids: set[str],
) -> tuple[list[tuple[str, str, str]], set[str], set[str]]:
    issues: list[tuple[str, str, str]] = []
    cyclic_ids: set[str] = set()
    superseded_ids: set[str] = set()
    reported_cycles: set[tuple[str, ...]] = set()

    for entry_id in sorted(valid_by_id):
        entry = valid_by_id[entry_id]
        target_id = entry.supersedes
        if target_id is None:
            continue
        if target_id == entry_id:
            cycle_key = (entry_id,)
            if cycle_key not in reported_cycles:
                reported_cycles.add(cycle_key)
                issues.append(
                    (
                        "memory-cycle",
                        entry.rel_path,
                        f"Entry '{entry_id}' supersedes itself.",
                    )
                )
            cyclic_ids.add(entry_id)
            superseded_ids.add(entry_id)
            continue
        if target_id not in valid_by_id:
            if target_id in other_scope_ids:
                issues.append(
                    (
                        "memory-broken-link",
                        entry.rel_path,
                        f"Cross-scope supersedes target '{target_id}' is not allowed.",
                    )
                )
            else:
                issues.append(
                    (
                        "memory-broken-link",
                        entry.rel_path,
                        f"Supersedes target '{target_id}' is missing or invalid.",
                    )
                )
            continue

        superseded_ids.add(target_id)
        seen: dict[str, int] = {}
        walked: list[str] = []
        cursor: str | None = entry_id
        while cursor is not None:
            if cursor in seen:
                cycle_members = walked[seen[cursor] :]
                cycle_key = tuple(sorted(cycle_members))
                if cycle_key not in reported_cycles:
                    reported_cycles.add(cycle_key)
                    anchor = valid_by_id[cycle_key[0]]
                    issues.append(
                        (
                            "memory-cycle",
                            anchor.rel_path,
                            f"Cyclic supersedes chain detected ({len(cycle_key)} entries).",
                        )
                    )
                cyclic_ids.update(cycle_key)
                break
            cur_entry = valid_by_id.get(cursor)
            if cur_entry is None:
                break
            seen[cursor] = len(walked)
            walked.append(cursor)
            cursor = cur_entry.supersedes

    return issues, superseded_ids, cyclic_ids


def _tokenize(text: str) -> frozenset[str]:
    return frozenset(
        tok
        for tok in _TOKEN_RE.findall(text.lower())
        if len(tok) >= 2 and tok not in _STOPWORDS
    )


def _sanitize_fence_markers(text: str) -> str:
    return _FENCE_MARKER_RE.sub(r"[ESCAPED:\1", text)


def _render_entry(entry: MemoryEntry) -> str:
    header = f"[{entry.scope}:{entry.id}]"
    if entry.tags:
        header = f"{header} tags={', '.join(entry.tags)}"
    return f"{header}\n{_sanitize_fence_markers(entry.body)}"


def _compute_memory_nonce(body: str) -> str:
    body_bytes = body.encode("utf-8")
    nonce = hashlib.sha256(body_bytes).hexdigest()[:12]
    attempt = 1
    while f"VIBE_MEMORY:{nonce}" in body or f"END_VIBE_MEMORY:{nonce}" in body:
        nonce = hashlib.sha256(body_bytes + f":{attempt}".encode("ascii")).hexdigest()[:12]
        attempt += 1
    return nonce


def _validate_token_budget(token_budget: object) -> int:
    if isinstance(token_budget, bool) or not isinstance(token_budget, int) or token_budget <= 0:
        raise ConfigError(
            f"Recall token budget must be a positive integer; got {token_budget!r}.",
            fix="Pass a positive integer token_budget.",
        )
    return token_budget


def recall_memory(
    repo_root: Path,
    query: str,
    *,
    scope: MemoryScope | None = None,
    token_budget: int = DEFAULT_RECALL_TOKEN_BUDGET,
) -> MemoryRecallResult:
    """Recall active, relevant memory entries within budget with fail-closed issue reporting."""
    budget = _validate_token_budget(token_budget)
    target_scopes: tuple[MemoryScope, ...]
    if scope is None:
        target_scopes = _SCOPES
    else:
        target_scopes = (_validate_scope(scope),)

    safe_root = _validate_root(repo_root)
    by_scope: dict[MemoryScope, dict[str, MemoryEntry]] = {}
    all_issues: list[tuple[str, str, str]] = []

    for sc in target_scopes:
        valid, issues, _count = _scan_scope(safe_root, sc)
        by_scope[sc] = valid
        all_issues.extend(issues)

    # Check duplicate IDs across scanned scopes.
    if len(target_scopes) == 2:
        dup_ids = sorted(set(by_scope["project"]) & set(by_scope["team"]))
        for dup_id in dup_ids:
            all_issues.append(
                (
                    "memory-duplicate-id",
                    f"{STATE_DIR}/{MEMORY_DIR}/project/{dup_id}.md",
                    f"Duplicate entry ID '{dup_id}' exists in both project and team scopes.",
                )
            )

    active_heads: list[MemoryEntry] = []
    for sc in target_scopes:
        other_ids: set[str] = set()
        for other_sc in target_scopes:
            if other_sc != sc:
                other_ids.update(by_scope[other_sc])
        link_issues, superseded_ids, cyclic_ids = _analyze_links(by_scope[sc], other_ids)
        all_issues.extend(link_issues)
        for entry_id, entry in by_scope[sc].items():
            if entry_id not in superseded_ids and entry_id not in cyclic_ids:
                active_heads.append(entry)

    incomplete_issues = tuple(
        f"{rule}: {rel_path}: {message}" for rule, rel_path, message in all_issues
    )

    query_tokens = _tokenize(query)
    if not query_tokens or not active_heads:
        return MemoryRecallResult(
            entries=(),
            nonce=_compute_memory_nonce(""),
            truncated=False,
            total_bytes=0,
            incomplete_issues=incomplete_issues,
        )

    scored: list[tuple[float, MemoryEntry]] = []
    q_len = len(query_tokens)
    for entry in active_heads:
        tag_tokens = _tokenize(" ".join(entry.tags))
        entry_tokens = tag_tokens | _tokenize(entry.body)
        matched = query_tokens & entry_tokens
        if not matched:
            continue
        matched_tags = query_tokens & tag_tokens
        score = min(1.0, (len(matched) + 0.1 * len(matched_tags)) / q_len)
        if score >= RELEVANCE_FLOOR:
            scored.append((score, entry))

    def _parse_ts(ts: str) -> datetime:
        return datetime.fromisoformat(ts[:-1] + "+00:00")

    scored.sort(key=lambda item: item[1].id)
    scored.sort(key=lambda item: _parse_ts(item[1].created_utc), reverse=True)
    scored.sort(key=lambda item: item[0], reverse=True)

    # Reserve worst-case outer nonce-fence overhead so fenced output stays within budget.
    fence_reserve = len("<<<VIBE_MEMORY:0123456789ab>>>\n\n<<<END_VIBE_MEMORY:0123456789ab>>>")
    max_bytes = max(0, budget * BYTES_PER_TOKEN - fence_reserve)
    selected: list[MemoryEntry] = []
    rendered_parts: list[str] = []
    total_bytes = 0
    truncated = False

    for _score, entry in scored:
        rendered = _render_entry(entry)
        sep_bytes = 2 if rendered_parts else 0
        needed = sep_bytes + len(rendered.encode("utf-8"))
        if total_bytes + needed > max_bytes:
            truncated = True
            break
        selected.append(entry)
        rendered_parts.append(rendered)
        total_bytes += needed

    body = "\n\n".join(rendered_parts)
    return MemoryRecallResult(
        entries=tuple(selected),
        nonce=_compute_memory_nonce(body),
        truncated=truncated,
        total_bytes=total_bytes,
        incomplete_issues=incomplete_issues,
    )


def format_memory_recall(result: MemoryRecallResult, *, fence: bool = True) -> str:
    """Format recall entries with sanitized fence markers and optional nonce fence."""
    body = "\n\n".join(_render_entry(entry) for entry in result.entries)
    if not fence:
        return body
    start = f"<<<VIBE_MEMORY:{result.nonce}>>>"
    end = f"<<<END_VIBE_MEMORY:{result.nonce}>>>"
    if not body:
        return f"{start}\n{end}"
    return f"{start}\n{body}\n{end}"


def doctor_memory(repo_root: Path) -> MemoryDoctorReport:
    """Validate both memory scopes and project .gitignore coverage fail-closed."""
    safe_root = _validate_root(repo_root)
    issues: list[tuple[str, str, str]] = []

    project_dir = ensure_within_root(safe_root, Path(STATE_DIR) / MEMORY_DIR / "project")
    if os.path.lexists(project_dir):
        if not project_dir.is_dir():
            raise SafetyError(
                f"Memory scope path is not a directory: {project_dir}",
                fix=f"Ensure '{STATE_DIR}/{MEMORY_DIR}/project' is a regular directory.",
            )
        ignore_issue = _check_project_gitignore(safe_root)
        if ignore_issue is not None:
            issues.append(ignore_issue)

    by_scope: dict[MemoryScope, dict[str, MemoryEntry]] = {}
    total_entries = 0
    for sc in _SCOPES:
        valid, scope_issues, count = _scan_scope(safe_root, sc)
        by_scope[sc] = valid
        issues.extend(scope_issues)
        total_entries += count

    dup_ids = sorted(set(by_scope["project"]) & set(by_scope["team"]))
    for dup_id in dup_ids:
        issues.append(
            (
                "memory-duplicate-id",
                f"{STATE_DIR}/{MEMORY_DIR}/project/{dup_id}.md",
                f"Duplicate entry ID '{dup_id}' exists in both project and team scopes.",
            )
        )

    for sc in _SCOPES:
        other_sc: MemoryScope = "team" if sc == "project" else "project"
        link_issues, _superseded, _cyclic = _analyze_links(
            by_scope[sc],
            set(by_scope[other_sc]),
        )
        issues.extend(link_issues)

    return MemoryDoctorReport(
        ok=len(issues) == 0,
        issues=tuple(issues),
        entry_count=total_entries,
    )
