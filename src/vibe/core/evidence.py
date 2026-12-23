"""Tamper-evident verification evidence writer, sanitizer, and verifier."""

import contextlib
import hashlib
import json
import os
import re
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, cast

from vibe.core.fs import atomic_write_text, ensure_within_root, read_text_utf8, sha256_file
from vibe.core.git_utils import get_head_commit, hash_workspace_blobs, list_repo_files
from vibe.core.models import STATE_DIR, ConfigError, SafetyError

EVIDENCE_DIR = "evidence"
EVIDENCE_SCHEMA_VERSION = 1
EVIDENCE_MAX_LINES = 200
EVIDENCE_MAX_BYTES = 20_000
EvidenceKind = Literal["green", "red", "fail"]

_WORK_DIR = "work"
_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_HEX_DIGITS = frozenset("0123456789abcdefABCDEF")
_VALID_KINDS = frozenset({"green", "red", "fail"})
_TRUNCATED_PREFIX = "[truncated]\n"


@dataclass(frozen=True, slots=True)
class EvidenceRecord:
    """Validated JSON metadata for a recorded `vibe check` execution."""

    schema_version: int
    id: str
    kind: EvidenceKind
    timestamp_utc: str
    stage: str
    gate: str | None
    recorded_exit_code: int
    git_head: str | None
    content_sha256: str
    log_file: str
    output_sha256: str

    def to_dict(self) -> dict[str, object]:
        """Serialize record into a JSON-compatible dictionary."""
        return {
            "schema_version": self.schema_version,
            "id": self.id,
            "kind": self.kind,
            "timestamp_utc": self.timestamp_utc,
            "stage": self.stage,
            "gate": self.gate,
            "recorded_exit_code": self.recorded_exit_code,
            "git_head": self.git_head,
            "content_sha256": self.content_sha256,
            "log_file": self.log_file,
            "output_sha256": self.output_sha256,
        }


def _is_safe_evidence_id(value: str) -> bool:
    return _SAFE_ID_RE.fullmatch(value) is not None and ".." not in value


def _is_strict_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_hex_sha(value: object, length: int = 64) -> bool:
    return (
        isinstance(value, str)
        and len(value) == length
        and all(ch in _HEX_DIGITS for ch in value)
    )


def _strip_trailing_slashes(value: str) -> str:
    end = len(value)
    while end > 0 and value[end - 1] in ("/", "\\"):
        end -= 1
    return value[:end]


def _is_within_dir(base: Path, candidate: Path) -> bool:
    base_norm = os.path.normcase(os.path.normpath(str(base)))
    cand_norm = os.path.normcase(os.path.normpath(str(candidate)))
    try:
        return os.path.commonpath([base_norm, cand_norm]) == base_norm
    except ValueError:
        return False


def resolve_work_record_dir(repo_root: Path, record_dir: Path) -> Path:
    """Resolve and validate that record_dir sits strictly inside <repo>/.vibe/work/."""
    safe_root = ensure_within_root(repo_root, repo_root)
    work_root = ensure_within_root(safe_root, safe_root / STATE_DIR / _WORK_DIR)
    candidate = ensure_within_root(safe_root, record_dir)

    if any(part.lower() == ".git" for part in candidate.relative_to(safe_root).parts):
        raise SafetyError(
            f"Refusing to write evidence inside .git: {record_dir}",
            fix=f"Pass a work directory under '{STATE_DIR}/{_WORK_DIR}/'.",
        )
    if candidate == work_root or not _is_within_dir(work_root, candidate):
        raise SafetyError(
            f"Record directory must be a subdirectory under {STATE_DIR}/{_WORK_DIR}/: {record_dir}",
            fix=f"Pass a work path such as '{STATE_DIR}/{_WORK_DIR}/build/<release>/<work-id>'.",
        )
    if candidate.exists() and not candidate.is_dir():
        raise SafetyError(
            f"Record target exists and is not a directory: {record_dir}",
            fix="Pass a directory path under .vibe/work/.",
        )
    return candidate


def _collect_machine_replacements(repo_root: Path) -> list[tuple[str, str]]:
    candidates: list[tuple[Path, str]] = [(repo_root, "<REPO>")]
    with contextlib.suppress(OSError):
        candidates.append((repo_root.resolve(), "<REPO>"))
    with contextlib.suppress(RuntimeError, OSError):
        home_dir = Path.home()
        candidates.append((home_dir, "<HOME>"))
        candidates.append((home_dir.resolve(), "<HOME>"))
    with contextlib.suppress(OSError):
        tmp_dir = Path(tempfile.gettempdir())
        candidates.append((tmp_dir, "<TMP>"))
        candidates.append((tmp_dir.resolve(), "<TMP>"))

    variants: dict[str, tuple[str, str]] = {}
    for path_obj, label in candidates:
        if path_obj == path_obj.parent:
            continue
        raw_forms: list[str] = [
            os.path.normpath(str(path_obj)),
            path_obj.as_posix(),
        ]
        with contextlib.suppress(OSError, ValueError):
            raw_forms.append(path_obj.resolve().as_uri())
        for raw_form in raw_forms:
            cleaned = _strip_trailing_slashes(raw_form)
            if len(cleaned) < 2:
                continue
            key = cleaned.lower() if os.name == "nt" else cleaned
            if key not in variants or label == "<REPO>":
                variants[key] = (cleaned, label)

    return sorted(variants.values(), key=lambda pair: len(pair[0]), reverse=True)


def _is_boundary_before(text: str, idx: int) -> bool:
    if idx <= 0:
        return True
    ch = text[idx - 1]
    return not (ch.isalnum() or ch in "_-./\\")


def _is_boundary_after(text: str, idx: int) -> bool:
    if idx >= len(text):
        return True
    ch = text[idx]
    if ch.isalnum() or ch in "_%-":
        return False
    if ch == "." and idx + 1 < len(text) and text[idx + 1].isalnum():
        return False
    return True


def _replace_at_boundaries(text: str, needle: str, replacement: str) -> str:
    if not needle:
        return text
    flags = re.IGNORECASE if os.name == "nt" else 0
    pattern = re.compile(re.escape(needle), flags)

    def _sub_match(match: re.Match[str]) -> str:
        if _is_boundary_before(text, match.start()) and _is_boundary_after(text, match.end()):
            return replacement
        return match.group(0)

    return pattern.sub(_sub_match, text)


def _cap_log_tail(text: str) -> str:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = normalized.splitlines()
    if not lines:
        return ""

    truncated = False
    if len(lines) > EVIDENCE_MAX_LINES:
        lines = lines[-(EVIDENCE_MAX_LINES - 1) :]
        truncated = True

    candidate = (_TRUNCATED_PREFIX if truncated else "") + "\n".join(lines) + "\n"
    if len(candidate.encode("utf-8")) <= EVIDENCE_MAX_BYTES:
        return candidate

    prefix_bytes = len(_TRUNCATED_PREFIX.encode("utf-8"))
    budget = max(1, EVIDENCE_MAX_BYTES - prefix_bytes)
    kept_reversed: list[str] = []
    used = 0
    max_tail_lines = EVIDENCE_MAX_LINES - 1
    for line in reversed(lines):
        if len(kept_reversed) >= max_tail_lines:
            break
        line_bytes = len((line + "\n").encode("utf-8"))
        if used + line_bytes <= budget:
            kept_reversed.append(line)
            used += line_bytes
        else:
            if not kept_reversed:
                clipped = (line + "\n").encode("utf-8")[-budget:].decode("utf-8", errors="ignore")
                clipped_line = clipped.rstrip("\n")
                if clipped_line:
                    kept_reversed.append(clipped_line)
            break
    kept_reversed.reverse()
    if not kept_reversed:
        return _TRUNCATED_PREFIX
    return _TRUNCATED_PREFIX + "\n".join(kept_reversed) + "\n"


def sanitize_evidence_log(text: str, *, repo_root: Path) -> str:
    """Replace local machine paths at boundaries and cap tail to 200 lines / 20 KB."""
    sanitized = text
    for needle, label in _collect_machine_replacements(repo_root):
        sanitized = _replace_at_boundaries(sanitized, needle, label)
    return _cap_log_tail(sanitized)


def compute_workspace_content_sha256(repo_root: Path) -> str:
    """Hash sorted (path, git_blob_oid) pairs for non-ignored repo files (excluding .vibe/work/)."""
    safe_root = ensure_within_root(repo_root, repo_root)
    work_prefix = f"{STATE_DIR}/{_WORK_DIR}"
    valid_paths: list[str] = []
    for rel in sorted(list_repo_files(safe_root)):
        if rel == work_prefix or rel.startswith(f"{work_prefix}/"):
            continue
        target = ensure_within_root(safe_root, Path(rel))
        if not target.is_file():
            continue
        valid_paths.append(rel)

    oids = hash_workspace_blobs(safe_root, valid_paths)
    hasher = hashlib.sha256()
    for rel, oid in zip(valid_paths, oids, strict=True):
        hasher.update(f"{rel}\0{oid}\n".encode())
    return hasher.hexdigest()


def _next_evidence_id(evidence_dir: Path, kind: EvidenceKind) -> tuple[str, str]:
    now = datetime.now(UTC)
    timestamp_utc = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    base_id = f"{now.strftime('%Y%m%dT%H%M%S%fZ')}_{kind}"
    candidate_id = base_id
    suffix = 2
    while (
        (evidence_dir / f"{candidate_id}.json").exists()
        or (evidence_dir / f"{candidate_id}.log").exists()
    ):
        candidate_id = f"{base_id}_{suffix}"
        suffix += 1
    return candidate_id, timestamp_utc


def write_evidence(
    repo_root: Path,
    record_dir: Path,
    *,
    kind: EvidenceKind,
    stage: str,
    gate: str | None,
    recorded_exit_code: int,
    raw_log_text: str,
) -> EvidenceRecord:
    """Atomically write sanitized log and SHA-256-verified JSON evidence under work dir."""
    safe_root = ensure_within_root(repo_root, repo_root)
    work_dir = resolve_work_record_dir(safe_root, record_dir)
    evidence_dir = ensure_within_root(safe_root, work_dir / EVIDENCE_DIR)
    if evidence_dir.exists() and not evidence_dir.is_dir():
        raise SafetyError(
            f"Evidence path exists and is not a directory: {evidence_dir}",
            fix="Remove or rename the conflicting file under the work directory.",
        )

    ev_id, timestamp_utc = _next_evidence_id(evidence_dir, kind)
    sanitized_log = sanitize_evidence_log(raw_log_text, repo_root=safe_root)
    output_sha256 = hashlib.sha256(sanitized_log.encode("utf-8")).hexdigest()
    content_sha256 = compute_workspace_content_sha256(safe_root)
    git_head = get_head_commit(safe_root)
    log_filename = f"{ev_id}.log"

    record = EvidenceRecord(
        schema_version=EVIDENCE_SCHEMA_VERSION,
        id=ev_id,
        kind=kind,
        timestamp_utc=timestamp_utc,
        stage=stage,
        gate=gate,
        recorded_exit_code=recorded_exit_code,
        git_head=git_head,
        content_sha256=content_sha256,
        log_file=log_filename,
        output_sha256=output_sha256,
    )

    log_path = ensure_within_root(safe_root, evidence_dir / log_filename)
    json_path = ensure_within_root(safe_root, evidence_dir / f"{ev_id}.json")
    atomic_write_text(log_path, sanitized_log, root=safe_root)
    atomic_write_text(
        json_path,
        json.dumps(record.to_dict(), indent=2, ensure_ascii=True) + "\n",
        root=safe_root,
    )
    return record


def load_evidence(repo_root: Path, work_dir: Path, evidence_id: str) -> EvidenceRecord | None:
    """Load and validate an evidence JSON file; return None when absent."""
    if not _is_safe_evidence_id(evidence_id):
        raise ConfigError(
            f"Invalid evidence ID '{evidence_id}'.",
            fix="Use bare alphanumeric evidence IDs generated by 'vibe check --record'.",
        )
    safe_root = ensure_within_root(repo_root, repo_root)
    safe_work = ensure_within_root(safe_root, work_dir)
    json_path = ensure_within_root(safe_root, safe_work / EVIDENCE_DIR / f"{evidence_id}.json")
    if not json_path.exists():
        return None
    if not json_path.is_file():
        raise ConfigError(
            f"Evidence metadata path is not a regular file: {json_path}",
            fix="Re-record evidence with 'vibe check --record <work-dir>'.",
        )

    fix_msg = f"Re-record evidence with 'vibe check --record' ({evidence_id})."
    text = read_text_utf8(json_path, root=safe_root, allow_bom=True, refuse_hardlink=True)
    try:
        parsed: object = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ConfigError(f"Malformed evidence JSON '{evidence_id}': {exc}", fix=fix_msg) from exc

    if not isinstance(parsed, dict):
        raise ConfigError(f"Evidence JSON '{evidence_id}' must be an object.", fix=fix_msg)
    parsed_dict = cast(dict[object, object], parsed)
    obj: dict[str, object] = {}
    for key, val in parsed_dict.items():
        if not isinstance(key, str):
            raise ConfigError(f"Evidence JSON '{evidence_id}' has non-string key.", fix=fix_msg)
        obj[key] = val

    schema_version = obj.get("schema_version")
    if not _is_strict_int(schema_version) or schema_version != EVIDENCE_SCHEMA_VERSION:
        raise ConfigError(
            f"Unsupported schema_version in evidence '{evidence_id}'.",
            fix=fix_msg,
        )

    rec_id = obj.get("id")
    if not isinstance(rec_id, str) or rec_id != evidence_id:
        raise ConfigError(f"Evidence ID mismatch in '{evidence_id}.json'.", fix=fix_msg)

    kind_raw = obj.get("kind")
    if not isinstance(kind_raw, str) or kind_raw not in _VALID_KINDS:
        raise ConfigError(f"Invalid evidence kind in '{evidence_id}.json'.", fix=fix_msg)
    kind: EvidenceKind = "green" if kind_raw == "green" else (
        "red" if kind_raw == "red" else "fail"
    )

    timestamp_utc = obj.get("timestamp_utc")
    stage = obj.get("stage")
    gate = obj.get("gate")
    recorded_exit_code = obj.get("recorded_exit_code")
    git_head = obj.get("git_head")
    content_sha256 = obj.get("content_sha256")
    log_file = obj.get("log_file")
    output_sha256 = obj.get("output_sha256")

    if not isinstance(timestamp_utc, str) or not timestamp_utc.strip():
        raise ConfigError(f"Invalid timestamp_utc in '{evidence_id}.json'.", fix=fix_msg)
    if not isinstance(stage, str) or not stage.strip():
        raise ConfigError(f"Invalid stage in '{evidence_id}.json'.", fix=fix_msg)
    if gate is not None and not isinstance(gate, str):
        raise ConfigError(f"Invalid gate in '{evidence_id}.json'.", fix=fix_msg)
    if not _is_strict_int(recorded_exit_code):
        raise ConfigError(f"Invalid recorded_exit_code in '{evidence_id}.json'.", fix=fix_msg)
    if git_head is not None and (
        not isinstance(git_head, str)
        or not git_head
        or any(ch not in _HEX_DIGITS for ch in git_head)
    ):
        raise ConfigError(f"Invalid git_head in '{evidence_id}.json'.", fix=fix_msg)
    if not _is_hex_sha(content_sha256):
        raise ConfigError(f"Invalid content_sha256 in '{evidence_id}.json'.", fix=fix_msg)
    if not isinstance(log_file, str) or log_file != f"{evidence_id}.log":
        raise ConfigError(f"Invalid log_file in '{evidence_id}.json'.", fix=fix_msg)
    if not _is_hex_sha(output_sha256):
        raise ConfigError(f"Invalid output_sha256 in '{evidence_id}.json'.", fix=fix_msg)

    assert isinstance(recorded_exit_code, int)
    assert isinstance(content_sha256, str)
    assert isinstance(output_sha256, str)
    return EvidenceRecord(
        schema_version=EVIDENCE_SCHEMA_VERSION,
        id=rec_id,
        kind=kind,
        timestamp_utc=timestamp_utc,
        stage=stage,
        gate=gate,
        recorded_exit_code=recorded_exit_code,
        git_head=git_head,
        content_sha256=content_sha256.lower(),
        log_file=log_file,
        output_sha256=output_sha256.lower(),
    )


def verify_evidence(
    repo_root: Path,
    work_dir: Path,
    evidence_id: str,
    *,
    expected_content_sha256: str | None = None,
) -> tuple[EvidenceRecord | None, list[tuple[str, str, str]]]:
    """Verify one evidence ID's metadata, log integrity, exit status, and content freshness."""
    if not _is_safe_evidence_id(evidence_id):
        return (
            None,
            [
                (
                    "evidence-missing",
                    f"Invalid evidence ID '{evidence_id}'",
                    "Record fresh evidence with 'vibe check --record <work-dir>'",
                )
            ],
        )

    safe_root = ensure_within_root(repo_root, repo_root)
    safe_work = ensure_within_root(safe_root, work_dir)
    record = load_evidence(safe_root, safe_work, evidence_id)
    if record is None:
        return (
            None,
            [
                (
                    "evidence-missing",
                    f"Evidence metadata not found: {evidence_id}.json",
                    "Record fresh evidence with 'vibe check --record <work-dir>'",
                )
            ],
        )

    issues: list[tuple[str, str, str]] = []
    log_path = ensure_within_root(safe_root, safe_work / EVIDENCE_DIR / record.log_file)
    if not log_path.exists() or not log_path.is_file():
        issues.append(
            (
                "evidence-missing",
                f"Evidence log file missing: {record.log_file}",
                "Record fresh evidence with 'vibe check --record <work-dir>'",
            )
        )
    else:
        actual_sha = sha256_file(log_path, root=safe_root, refuse_hardlink=True)
        if actual_sha != record.output_sha256:
            issues.append(
                (
                    "evidence-tampered",
                    f"Evidence log digest mismatch for {record.id}",
                    "Re-run 'vibe check --record <work-dir>' without editing log files",
                )
            )

    expected_exit = 0 if record.kind == "green" else 1
    if record.recorded_exit_code != expected_exit:
        issues.append(
            (
                "evidence-failed",
                f"Evidence {record.id} has inconsistent exit code {record.recorded_exit_code}",
                "Re-run 'vibe check --record <work-dir>'",
            )
        )

    if (
        record.kind == "green"
        and expected_content_sha256 is not None
        and record.content_sha256 != expected_content_sha256.lower()
    ):
        issues.append(
            (
                "evidence-stale",
                f"Evidence {record.id} does not match current code snapshot",
                "Re-run 'vibe check --record <work-dir>' after final code changes",
            )
        )
    return record, issues
