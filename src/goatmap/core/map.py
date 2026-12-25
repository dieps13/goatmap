"""Deterministic stdlib codebase symbol map builder and formatters."""

import hashlib
import json
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from goatmap.core.fs import ensure_within_root
from goatmap.core.git_utils import is_git_repo
from goatmap.core.models import (
    CAMP_DIR_REL_PATH,
    GOAT_DIR,
    LITERATURE_ARCHIVE_REL_PATHS,
    ConfigError,
    GitError,
    SafetyError,
)

DEFAULT_MAP_BUDGET = 2048
MIN_MAP_BUDGET = 256
MAX_MAP_BUDGET = 65536

_BINARY_PROBE_BYTES = 8192
_MAX_SOURCE_BYTES = 2_000_000
_EXCLUDED_SEGMENTS = frozenset({".git"})
_CONTROL_CHAR_RE = re.compile(r"[\x00-\x1f\x7f-\x9f]")
_SHARED_DIR_RE = re.compile(
    r"(?:util|helper|lib|common|shared|core|model|schema|api)",
    re.IGNORECASE,
)
_BLOCK_COMMENT_RE = re.compile(r"/\*[\s\S]*?\*/")
_PY_TRIPLE_QUOTE_RE = re.compile(r'("""[\s\S]*?"""|\'\'\'[\s\S]*?\'\'\')')

_PY_PATTERNS = (
    re.compile(r"^(?:class|(?:async[ \t]+)?def)[ \t]+([A-Za-z_][A-Za-z0-9_]*)\b", re.MULTILINE),
)
_JS_TS_PATTERNS = (
    re.compile(
        r"^(?:(?:export|default|declare|abstract|async)[ \t]+)*"
        r"(?:function(?:[ \t]*\*)?|class|interface|(?:const[ \t]+)?enum|type)"
        r"[ \t]+([A-Za-z_$][A-Za-z0-9_$]*)\b",
        re.MULTILINE,
    ),
)
_GO_PATTERNS = (
    re.compile(
        r"^func[ \t]+(?:\([^)\n]*\)[ \t]*)?([A-Za-z_][A-Za-z0-9_]*)[ \t]*[\[(]",
        re.MULTILINE,
    ),
    re.compile(
        r"^type[ \t]+([A-Za-z_][A-Za-z0-9_]*)(?:\[[^\]\n]*\])?[ \t]+(?:struct|interface)\b",
        re.MULTILINE,
    ),
)
_RUST_PATTERNS = (
    re.compile(
        r"^(?:(?:pub(?:\([^)\n]*\))?|async|unsafe|const)[ \t]+)*"
        r"(?:fn|struct|enum|trait|type)[ \t]+([A-Za-z_][A-Za-z0-9_]*)\b",
        re.MULTILINE,
    ),
)
_JAVA_CS_PATTERNS = (
    re.compile(
        r"^[ \t]*(?:(?:public|private|protected|internal|static|final|sealed|abstract|"
        r"partial|readonly|non-sealed|strictfp|ref|new)[ \t]+)*"
        r"(?:record[ \t]+(?:class|struct)|class|interface|enum|record|struct)"
        r"[ \t]+([A-Za-z_][A-Za-z0-9_]*)\b",
        re.MULTILINE,
    ),
)
_C_CPP_PATTERNS = (
    re.compile(
        r"^(?:struct|class|enum(?:[ \t]+(?:class|struct))?)"
        r"[ \t]+([A-Za-z_][A-Za-z0-9_]*)[ \t]*(?:final[ \t]*)?(?:[:{;]|\n[ \t]*\{)",
        re.MULTILINE,
    ),
    re.compile(
        r"^typedef[ \t]+[^(\n;]*\([ \t]*\*[ \t]*([A-Za-z_][A-Za-z0-9_]*)[ \t]*\)"
        r"[ \t]*\([^;\n]*\)[ \t]*;",
        re.MULTILINE,
    ),
    re.compile(
        r"^typedef[ \t]+(?:struct|enum|union)(?:[ \t]+[A-Za-z_][A-Za-z0-9_]*)?"
        r"[ \t]*\{[^}]*\}[ \t]*([A-Za-z_][A-Za-z0-9_]*)[ \t]*;",
        re.MULTILINE,
    ),
    re.compile(
        r"^typedef[ \t]+(?:[^\n;]*[ \t*])([A-Za-z_][A-Za-z0-9_]*)[ \t]*;",
        re.MULTILINE,
    ),
)

_EXT_PATTERNS: dict[str, tuple[re.Pattern[str], ...]] = {
    ".py": _PY_PATTERNS,
    ".ts": _JS_TS_PATTERNS,
    ".tsx": _JS_TS_PATTERNS,
    ".js": _JS_TS_PATTERNS,
    ".jsx": _JS_TS_PATTERNS,
    ".mjs": _JS_TS_PATTERNS,
    ".cjs": _JS_TS_PATTERNS,
    ".go": _GO_PATTERNS,
    ".rs": _RUST_PATTERNS,
    ".java": _JAVA_CS_PATTERNS,
    ".cs": _JAVA_CS_PATTERNS,
    ".c": _C_CPP_PATTERNS,
    ".h": _C_CPP_PATTERNS,
    ".cpp": _C_CPP_PATTERNS,
    ".hpp": _C_CPP_PATTERNS,
}


@dataclass(frozen=True, slots=True)
class MapEntry:
    """Normalized POSIX path and its capped top-level symbol identifiers."""

    path: str
    symbols: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class CodebaseMapResult:
    """Deterministic codebase map output with nonce and truncation metadata."""

    nonce: str
    budget_bytes: int
    truncated: bool
    body: str
    entries: tuple[MapEntry, ...]


def _validate_budget(budget_bytes: object) -> int:
    if (
        isinstance(budget_bytes, bool)
        or not isinstance(budget_bytes, int)
        or not (MIN_MAP_BUDGET <= budget_bytes <= MAX_MAP_BUDGET)
    ):
        raise ConfigError(
            f"Map budget must be an integer between {MIN_MAP_BUDGET} and {MAX_MAP_BUDGET} bytes; "
            f"got {budget_bytes!r}.",
            fix=f"Pass --budget with an integer in [{MIN_MAP_BUDGET}, {MAX_MAP_BUDGET}].",
        )
    return budget_bytes


def _list_candidate_paths(safe_root: Path) -> list[str]:
    if not is_git_repo(safe_root):
        raise GitError(
            "Target directory is not inside a git repository.",
            fix="Run inside a git repository or initialize with 'git init'.",
        )
    env = {
        **os.environ,
        "GIT_LITERAL_PATHSPECS": "0",
        "GIT_ICASE_PATHSPECS": "0",
    }
    try:
        proc = subprocess.run(
            ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            cwd=safe_root,
            env=env,
            shell=False,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=15.0,
            check=False,
        )
    except FileNotFoundError as exc:
        raise GitError(
            "git executable not found on PATH.",
            fix="Install Git and ensure 'git' is available on PATH.",
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise GitError(
            "git ls-files timed out after 15.0s.",
            fix="Verify repository health and retry.",
        ) from exc
    except OSError as exc:
        raise GitError(
            f"Failed to execute git in {safe_root}: {exc}",
            fix="Verify repository directory and git installation.",
        ) from exc

    if proc.returncode != 0:
        detail = proc.stderr.decode("utf-8", errors="replace").strip() or (
            f"exit code {proc.returncode}"
        )
        raise GitError(
            f"Failed to list repository files: {detail}",
            fix="Ensure the target directory is a git repository and retry.",
        )

    seen: set[str] = set()
    candidates: list[str] = []
    for raw_entry in proc.stdout.split(b"\x00"):
        if not raw_entry:
            continue
        rel = raw_entry.decode("utf-8", errors="replace").replace("\\", "/")
        if rel in seen:
            continue
        seen.add(rel)
        if _CONTROL_CHAR_RE.search(rel) is not None:
            continue
        posix_path = PurePosixPath(rel)
        if rel == CAMP_DIR_REL_PATH or rel.startswith(f"{CAMP_DIR_REL_PATH}/"):
            continue
        if rel == GOAT_DIR or rel.startswith(f"{GOAT_DIR}/"):
            continue
        if any(
            rel == prefix or rel.startswith(f"{prefix}/")
            for prefix in LITERATURE_ARCHIVE_REL_PATHS
        ):
            continue
        if any(part.lower() in _EXCLUDED_SEGMENTS for part in posix_path.parts):
            continue
        if posix_path.suffix.lower() not in _EXT_PATTERNS:
            continue
        candidates.append(rel)
    return candidates


def _read_candidate_text(safe_root: Path, rel: str) -> str | None:
    safe_file = ensure_within_root(safe_root, Path(rel))
    if not os.path.lexists(safe_file):
        return None
    if not safe_file.is_file():
        return None
    try:
        stat_result = os.lstat(safe_file)
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise SafetyError(
            f"Cannot inspect path metadata for {safe_file}: {exc}",
            fix="Check directory permissions and retry.",
        ) from exc
    if stat_result.st_nlink > 1:
        raise SafetyError(
            f"Hardlink refused: {safe_file}",
            fix="Replace hardlinked files with independent regular files.",
        )
    if stat_result.st_size > _MAX_SOURCE_BYTES:
        return None
    try:
        raw = safe_file.read_bytes()
    except OSError as exc:
        raise SafetyError(
            f"Cannot read file {safe_file}: {exc}",
            fix="Verify the file exists and is readable.",
        ) from exc
    if b"\x00" in raw[:_BINARY_PROBE_BYTES]:
        return None
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None


def _strip_multiline_noncode(text: str, ext: str) -> str:
    if ext == ".py":
        return _PY_TRIPLE_QUOTE_RE.sub(lambda m: "\n" * m.group(0).count("\n"), text)
    return _BLOCK_COMMENT_RE.sub(lambda m: "\n" * m.group(0).count("\n"), text)


def _extract_symbols(text: str, ext: str) -> tuple[str, ...]:
    normalized = _strip_multiline_noncode(text.replace("\r\n", "\n").replace("\r", "\n"), ext)
    patterns = _EXT_PATTERNS[ext]
    matches: list[tuple[int, str]] = [
        (match.start(), match.group(1))
        for pattern in patterns
        for match in pattern.finditer(normalized)
    ]
    matches.sort(key=lambda item: item[0])
    seen: set[str] = set()
    public: list[str] = []
    private: list[str] = []
    for _pos, name in matches:
        if name not in seen:
            seen.add(name)
            if name.startswith("_"):
                private.append(name)
            else:
                public.append(name)
    return tuple((*public, *private))


def _rank_and_cap_entries(items: list[tuple[str, tuple[str, ...]]]) -> list[MapEntry]:
    grouped: dict[str, list[tuple[str, tuple[str, ...]]]] = {}
    for rel, symbols in items:
        parent = PurePosixPath(rel).parent.as_posix()
        grouped.setdefault(parent, []).append((rel, symbols))

    def dir_key(directory: str) -> tuple[int, str]:
        is_shared = any(
            _SHARED_DIR_RE.search(seg) for seg in PurePosixPath(directory).parts
        )
        return (0 if is_shared else 1, directory)

    ranked: list[MapEntry] = []
    for directory in sorted(grouped, key=dir_key):
        folder_files = sorted(grouped[directory], key=lambda item: item[0])
        max_syms = 1 if len(folder_files) > 8 else 3
        for rel, symbols in folder_files:
            ranked.append(MapEntry(path=rel, symbols=symbols[:max_syms]))
    return ranked


def _utf8_len(text: str) -> int:
    return len(text.encode("utf-8"))


def _apply_budget(
    ranked_entries: list[MapEntry],
    budget_bytes: int,
) -> tuple[str, tuple[MapEntry, ...], bool]:
    total = len(ranked_entries)
    if total == 0:
        return "", (), False

    emitted: list[MapEntry] = []
    lines: list[str] = []
    used_bytes = 0

    for idx, entry in enumerate(ranked_entries):
        line = f"{entry.path}: {', '.join(entry.symbols)}"
        sep_len = 1 if lines else 0
        candidate_bytes = used_bytes + sep_len + _utf8_len(line)
        remaining_after = total - (idx + 1)
        reserve = 0 if remaining_after == 0 else _utf8_len(f"\n... (+{remaining_after} more)")
        if candidate_bytes + reserve > budget_bytes:
            break
        emitted.append(entry)
        lines.append(line)
        used_bytes = candidate_bytes

    if len(emitted) == total:
        return "\n".join(lines), tuple(emitted), False

    remaining = total - len(emitted)
    suffix = f"... (+{remaining} more)"
    if lines:
        return "\n".join([*lines, suffix]), tuple(emitted), True
    encoded = suffix.encode("utf-8")
    body = (
        encoded[:budget_bytes].decode("utf-8", errors="ignore")
        if len(encoded) > budget_bytes
        else suffix
    )
    return body, (), True


def compute_map_nonce(body: str) -> str:
    """Compute a 12-hex SHA-256 nonce guaranteed absent from map fence markers in body."""
    body_bytes = body.encode("utf-8")
    nonce = hashlib.sha256(body_bytes).hexdigest()[:12]
    attempt = 1
    while f"GOAT_MAP:{nonce}" in body or f"END_GOAT_MAP:{nonce}" in body:
        nonce = hashlib.sha256(body_bytes + f":{attempt}".encode("ascii")).hexdigest()[:12]
        attempt += 1
    return nonce


def build_codebase_map(
    repo_root: Path,
    *,
    budget_bytes: int = DEFAULT_MAP_BUDGET,
) -> CodebaseMapResult:
    """Build a deterministic, byte-bounded codebase symbol map for a git repository."""
    budget = _validate_budget(budget_bytes)
    safe_root = ensure_within_root(repo_root, repo_root)
    if not safe_root.exists() or not safe_root.is_dir():
        raise ConfigError(
            f"Directory not found or invalid: {repo_root}",
            fix="Pass an existing repository directory with -C <dir>.",
        )
    candidates = _list_candidate_paths(safe_root)

    extracted: list[tuple[str, tuple[str, ...]]] = []
    for rel in candidates:
        text = _read_candidate_text(safe_root, rel)
        if text is None:
            continue
        symbols = _extract_symbols(text, PurePosixPath(rel).suffix.lower())
        if symbols:
            extracted.append((rel, symbols))

    ranked = _rank_and_cap_entries(extracted)
    body, emitted, truncated = _apply_budget(ranked, budget)
    nonce = compute_map_nonce(body)
    return CodebaseMapResult(
        nonce=nonce,
        budget_bytes=budget,
        truncated=truncated,
        body=body,
        entries=emitted,
    )


def format_codebase_map_text(result: CodebaseMapResult, *, fence: bool = True) -> str:
    """Format a codebase map result as plain text, optionally wrapped in nonce fence markers."""
    if not fence:
        return result.body
    start = f"<<<GOAT_MAP:{result.nonce}>>>"
    end = f"<<<END_GOAT_MAP:{result.nonce}>>>"
    if not result.body:
        return f"{start}\n{end}"
    return f"{start}\n{result.body}\n{end}"


def format_codebase_map_json(result: CodebaseMapResult) -> str:
    """Format a codebase map result as a single ASCII-only JSON object."""
    payload: dict[str, object] = {
        "schema_version": 1,
        "status": "pass",
        "exit_code": 0,
        "stage": "map",
        "nonce": result.nonce,
        "budget_bytes": result.budget_bytes,
        "truncated": result.truncated,
        "entries": [
            {"path": entry.path, "symbols": list(entry.symbols)}
            for entry in result.entries
        ],
    }
    return json.dumps(payload, ensure_ascii=True)
