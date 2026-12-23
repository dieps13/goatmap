"""Directional threshold ratchets and expiring exception evaluation."""

import json
import os
import re
import stat
import tomllib
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import cast

from vibe.core import (
    ConfigError,
    Finding,
    GitError,
    SafetyError,
    VibeConfig,
    ensure_within_root,
    has_head_commit,
    run_git,
    validate_git_ref,
)

_TIER_RANK: dict[str, int] = {"external": 0, "project": 1, "suite": 2}
_ISO_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_ASCII_NUMBER_RE = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
_MAX_PROTECTED_FILE_BYTES = 2 * 1024 * 1024
_DISALLOWED_REPARSE_TAGS = frozenset({
    0xA0000003,
    0xA000000C,
    0xA000001D,
})


def _resolve_base_ref(repo_root: Path, base: str | None) -> str | None:
    if base is not None:
        validate_git_ref(repo_root, base)
        return base.strip()
    if has_head_commit(repo_root):
        return "HEAD"
    return None


def _read_raw_utf8_no_bom_strip(repo_root: Path, rel_path: str) -> str | None:
    live_path = ensure_within_root(repo_root, Path(rel_path))
    try:
        lst = os.lstat(live_path)
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise SafetyError(
            f"Cannot inspect file metadata for {rel_path}: {exc}",
            fix="Check file permissions and retry.",
        ) from exc
    lreparse_tag: object = getattr(lst, "st_reparse_tag", 0)
    if stat.S_ISLNK(lst.st_mode) or (
        isinstance(lreparse_tag, int) and lreparse_tag in _DISALLOWED_REPARSE_TAGS
    ):
        raise SafetyError(
            f"Symlink or junction refused: {rel_path}",
            fix="Replace symlinks or directory junctions with regular files.",
        )
    if not stat.S_ISREG(lst.st_mode):
        raise SafetyError(
            f"Non-regular file refused: {rel_path}",
            fix="Replace with a regular file.",
        )
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    try:
        fd = os.open(live_path, flags)
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise SafetyError(
            f"Cannot open file {rel_path}: {exc}",
            fix="Ensure the path is a readable regular file without symlinks.",
        ) from exc
    try:
        st = os.fstat(fd)
        reparse_tag: object = getattr(st, "st_reparse_tag", 0)
        is_reparse = isinstance(reparse_tag, int) and reparse_tag in _DISALLOWED_REPARSE_TAGS
        if stat.S_ISLNK(st.st_mode) or is_reparse:
            raise SafetyError(
                f"Symlink or junction refused: {rel_path}",
                fix="Replace symlinks or directory junctions with regular files.",
            )
        if not stat.S_ISREG(st.st_mode):
            raise SafetyError(
                f"Non-regular file refused: {rel_path}",
                fix="Replace with a regular file.",
            )
        if st.st_nlink > 1:
            raise SafetyError(
                f"Hardlink refused: {rel_path}",
                fix="Replace hardlinked files with independent regular files.",
            )
        if st.st_size > _MAX_PROTECTED_FILE_BYTES:
            raise SafetyError(
                f"File exceeds {_MAX_PROTECTED_FILE_BYTES}-byte limit: {rel_path}",
                fix="Keep protected config and ratchet target files within 2 MB.",
            )
        chunks: list[bytes] = []
        total = 0
        while total <= _MAX_PROTECTED_FILE_BYTES:
            chunk = os.read(fd, min(65536, _MAX_PROTECTED_FILE_BYTES + 1 - total))
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
    finally:
        os.close(fd)
    if total > _MAX_PROTECTED_FILE_BYTES:
        raise SafetyError(
            f"File exceeds {_MAX_PROTECTED_FILE_BYTES}-byte limit: {rel_path}",
            fix="Keep protected config and ratchet target files within 2 MB.",
        )
    raw = b"".join(chunks)
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise SafetyError(
            f"File is not valid UTF-8: {rel_path}",
            fix="Re-save the file as UTF-8.",
        ) from exc


def _load_base_file(repo_root: Path, rel_path: str, ref: str | None) -> str | None:
    if ref is None:
        return None
    ls_proc = run_git(repo_root, ["ls-tree", ref, "--", f":(literal){rel_path}"])
    if ls_proc.returncode != 0:
        detail = ls_proc.stderr.strip() or f"exit code {ls_proc.returncode}"
        raise GitError(
            f"Failed to inspect git tree for '{rel_path}': {detail}",
            fix="Verify repository health and --base reference, then retry.",
        )
    entries = ls_proc.stdout.strip().splitlines()
    if not entries:
        return None
    meta = entries[0].split("\t", 1)[0].split()
    if len(meta) == 3 and meta[0] == "120000":
        raise SafetyError(
            f"Symlink in git tree refused: {rel_path}",
            fix="Replace symlinks in git history with regular files.",
        )
    if len(meta) != 3 or meta[1] != "blob":
        return None
    proc = run_git(repo_root, ["show", f"{ref}:{rel_path}"], preserve_newlines=True)
    if proc.returncode != 0:
        detail = proc.stderr.strip() or f"exit code {proc.returncode}"
        raise GitError(
            f"Failed to read git blob for '{rel_path}' at '{ref}': {detail}",
            fix="Verify repository health and --base reference, then retry.",
        )
    return proc.stdout


def _parse_expiry(raw: str, *, exc_id: str) -> date:
    if _ISO_DATE_RE.fullmatch(raw) is None:
        raise ConfigError(
            f"Invalid expiry date for exception '{exc_id}': expected YYYY-MM-DD.",
            fix="Set expiry to a valid ISO calendar date YYYY-MM-DD in vibe.toml.",
        )
    try:
        return date.fromisoformat(raw)
    except ValueError as exc:
        raise ConfigError(
            f"Invalid expiry date for exception '{exc_id}': {raw}.",
            fix="Set expiry to a valid ISO calendar date YYYY-MM-DD in vibe.toml.",
        ) from exc


def _compile_ratchet_pattern(
    raw_pattern: str,
    *,
    ratchet_id: str,
    flags: int = 0,
) -> re.Pattern[str]:
    try:
        compiled = re.compile(raw_pattern, flags)
    except re.error as exc:
        raise ConfigError(
            f"Invalid regex for ratchet '{ratchet_id}': {exc}",
            fix="Fix the ratchet pattern in vibe.toml.",
        ) from exc
    if compiled.groups != 1:
        raise ConfigError(
            f"Regex for ratchet '{ratchet_id}' must contain exactly one capturing group.",
            fix="Update the ratchet pattern to have one numeric capturing group.",
        )
    return compiled


def _parse_numeric(raw: str, *, ratchet_id: str, rel_path: str) -> Decimal:
    cleaned = raw.strip()
    if _ASCII_NUMBER_RE.fullmatch(cleaned) is None:
        raise ConfigError(
            f"Ratchet '{ratchet_id}' in {rel_path} matched a non-numeric value.",
            fix="Ensure the ratchet pattern capture group matches an ASCII decimal number.",
        )
    try:
        value = Decimal(cleaned)
    except InvalidOperation as exc:
        raise ConfigError(
            f"Ratchet '{ratchet_id}' in {rel_path} matched a non-numeric value.",
            fix="Ensure the ratchet pattern capture group matches an ASCII decimal number.",
        ) from exc
    if not value.is_finite():
        raise ConfigError(
            f"Ratchet '{ratchet_id}' in {rel_path} matched a non-finite number.",
            fix="Ensure the ratchet pattern capture group matches a finite ASCII decimal number.",
        )
    return value


def _is_loosened(direction: str, old_val: Decimal, new_val: Decimal) -> bool:
    if direction == "min":
        return new_val < old_val
    if direction == "max":
        return new_val > old_val
    raise ConfigError(
        f"Invalid ratchet direction '{direction}': expected 'min' or 'max'.",
        fix="Set direction to 'min' or 'max' in vibe.toml.",
    )


def _canonical_json(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def active_floor_waiver_ids(
    config: VibeConfig,
    *,
    today: date | None = None,
) -> set[str]:
    """Return active unexpired exception IDs prefixed with 'floor:'."""
    current_day = today if today is not None else datetime.now(UTC).date()
    return {
        exc.id
        for exc in config.gates.exceptions
        if exc.id.startswith("floor:") and _parse_expiry(exc.expiry, exc_id=exc.id) >= current_day
    }


def evaluate_ratchets_and_exceptions(
    repo_root: Path,
    config: VibeConfig,
    *,
    base: str | None = None,
    today: date | None = None,
) -> list[Finding]:
    """Evaluate expiring exceptions and directional ratchets ordered external > project > suite."""
    current_day = today if today is not None else datetime.now(UTC).date()
    findings: list[Finding] = []
    active_ids: set[str] = set()

    for exc in config.gates.exceptions:
        expiry_date = _parse_expiry(exc.expiry, exc_id=exc.id)
        if expiry_date < current_day:
            findings.append(
                Finding(
                    path=config.source_path,
                    line=None,
                    rule="exception-expired",
                    message=f"Exception '{exc.id}' expired on {exc.expiry}",
                    fix="Remove the expired exception or renew with explicit approval",
                )
            )
        else:
            active_ids.add(exc.id)

    ordered = sorted(
        config.gates.ratchets,
        key=lambda rule: (_TIER_RANK.get(rule.tier, 99), rule.id),
    )
    if not ordered:
        return findings

    base_ref = _resolve_base_ref(repo_root, base)
    if base_ref is None:
        return findings

    for ratchet in ordered:
        base_raw = _load_base_file(repo_root, ratchet.file, base_ref)
        if base_raw is None:
            continue
        live_raw = _read_raw_utf8_no_bom_strip(repo_root, ratchet.file)
        if live_raw is None:
            continue
        base_text = base_raw.removeprefix("\ufeff").replace("\r\n", "\n")
        live_text = live_raw.removeprefix("\ufeff").replace("\r\n", "\n")
        pattern = _compile_ratchet_pattern(
            ratchet.pattern,
            ratchet_id=ratchet.id,
            flags=re.MULTILINE,
        )
        base_matches = list(pattern.finditer(base_text))
        live_matches = list(pattern.finditer(live_text))
        if not base_matches:
            continue
        if len(live_matches) != len(base_matches):
            if ratchet.id not in active_ids:
                findings.append(
                    Finding(
                        path=ratchet.file,
                        line=None,
                        rule="ratchet-loosened",
                        message=(
                            f"Ratchet '{ratchet.id}' ({ratchet.tier}) match count changed "
                            f"({len(base_matches)} -> {len(live_matches)})"
                        ),
                        fix=(
                            "Restore threshold lines or add an unexpired "
                            "[[gates.exceptions]] entry"
                        ),
                    )
                )
            continue
        for base_match, live_match in zip(base_matches, live_matches, strict=True):
            old_raw = base_match.group(1)
            new_raw = live_match.group(1)
            old_val = _parse_numeric(old_raw, ratchet_id=ratchet.id, rel_path=ratchet.file)
            new_val = _parse_numeric(new_raw, ratchet_id=ratchet.id, rel_path=ratchet.file)
            if _is_loosened(ratchet.direction, old_val, new_val) and ratchet.id not in active_ids:
                findings.append(
                    Finding(
                        path=ratchet.file,
                        line=None,
                        rule="ratchet-loosened",
                        message=(
                            f"Ratchet '{ratchet.id}' ({ratchet.tier}) loosened "
                            f"({old_raw.strip()} -> {new_raw.strip()})"
                        ),
                        fix="Restore threshold or add an unexpired [[gates.exceptions]] entry",
                    )
                )
    return findings


def _is_strict_ratchet_tightening_only(
    config: VibeConfig,
    norm_rel: str,
    base_raw: str,
    live_raw: str,
) -> bool:
    matching = [
        (rule, _compile_ratchet_pattern(rule.pattern, ratchet_id=rule.id))
        for rule in config.gates.ratchets
        if rule.file.lower() == norm_rel.lower()
    ]
    if not matching:
        return False

    base_lines = base_raw.splitlines(keepends=True)
    live_lines = live_raw.splitlines(keepends=True)
    if len(base_lines) != len(live_lines):
        return False

    changed_count = 0
    for base_line, live_line in zip(base_lines, live_lines, strict=True):
        if base_line == live_line:
            continue
        changed_count += 1
        matched_any = False
        for rule, pattern in matching:
            b_match = pattern.search(base_line)
            l_match = pattern.search(live_line)
            if b_match is None and l_match is None:
                continue
            if b_match is None or l_match is None:
                return False
            if (
                base_line[: b_match.start(1)] != live_line[: l_match.start(1)]
                or base_line[b_match.end(1) :] != live_line[l_match.end(1) :]
            ):
                return False
            old_val = _parse_numeric(b_match.group(1), ratchet_id=rule.id, rel_path=norm_rel)
            new_val = _parse_numeric(l_match.group(1), ratchet_id=rule.id, rel_path=norm_rel)
            if _is_loosened(rule.direction, old_val, new_val):
                return False
            matched_any = True
        if not matched_any:
            return False

    return changed_count > 0


def _is_exception_deletion_only(
    config: VibeConfig,
    norm_rel: str,
    base_norm: str,
    live_norm: str,
) -> bool:
    if norm_rel.lower() != config.source_path.replace("\\", "/").lower():
        return False

    base_doc = cast(dict[str, object], tomllib.loads(base_norm))
    live_doc = cast(dict[str, object], tomllib.loads(live_norm))

    base_gates_obj = base_doc.get("gates")
    if not isinstance(base_gates_obj, dict):
        return False
    base_gates = cast(dict[str, object], base_gates_obj)

    live_gates_obj = live_doc.get("gates")
    if live_gates_obj is None:
        live_gates: dict[str, object] = {}
    elif isinstance(live_gates_obj, dict):
        live_gates = cast(dict[str, object], live_gates_obj)
    else:
        return False

    base_top_rest = {k: v for k, v in base_doc.items() if k != "gates"}
    live_top_rest = {k: v for k, v in live_doc.items() if k != "gates"}
    if _canonical_json(base_top_rest) != _canonical_json(live_top_rest):
        return False

    base_gates_rest = {k: v for k, v in base_gates.items() if k != "exceptions"}
    live_gates_rest = {k: v for k, v in live_gates.items() if k != "exceptions"}
    if _canonical_json(base_gates_rest) != _canonical_json(live_gates_rest):
        return False

    base_exc_obj = base_gates.get("exceptions")
    live_exc_obj = live_gates.get("exceptions", [])
    if not isinstance(base_exc_obj, list) or not isinstance(live_exc_obj, list):
        return False

    base_exc = cast(list[object], base_exc_obj)
    live_exc = cast(list[object], live_exc_obj)
    if not base_exc or len(live_exc) >= len(base_exc):
        return False

    base_keys = [_canonical_json(item) for item in base_exc]
    live_keys = [_canonical_json(item) for item in live_exc]
    base_iter = iter(base_keys)
    return all(key in base_iter for key in live_keys)


def _uses_crlf_autocrlf(repo_root: Path, norm_rel: str) -> bool:
    """Return True only when git autocrlf=true governs norm_rel without eol/-text pinning."""
    attr_proc = run_git(
        repo_root,
        ["check-attr", "text", "eol", "--", norm_rel],
    )
    if attr_proc.returncode != 0:
        detail = attr_proc.stderr.strip() or f"exit code {attr_proc.returncode}"
        raise GitError(
            f"Failed to inspect git attributes for '{norm_rel}': {detail}",
            fix="Verify repository health and retry.",
        )
    for line in attr_proc.stdout.splitlines():
        parts = line.rsplit(":", 2)
        if len(parts) != 3:
            continue
        attr_name = parts[1].strip().lower()
        attr_val = parts[2].strip().lower()
        if attr_name == "eol" and attr_val in {"lf", "crlf"}:
            return False
        if attr_name == "text" and attr_val == "unset":
            return False
    cfg_proc = run_git(repo_root, ["config", "--get", "core.autocrlf"])
    if cfg_proc.returncode == 1 and not cfg_proc.stderr.strip():
        return False
    if cfg_proc.returncode != 0:
        detail = cfg_proc.stderr.strip() or f"exit code {cfg_proc.returncode}"
        raise GitError(
            f"Failed to read git core.autocrlf: {detail}",
            fix="Verify git configuration inside the repository.",
        )
    return cfg_proc.stdout.strip().lower() == "true"


def is_protected_edit_allowed_by_ratchets(
    repo_root: Path,
    config: VibeConfig,
    rel_path: str,
    *,
    base: str | None = None,
) -> bool:
    """Allow protected edit only for strict ratchet tightening or exception deletion."""
    norm_rel = rel_path.replace("\\", "/")
    base_ref = _resolve_base_ref(repo_root, base)
    base_raw = _load_base_file(repo_root, norm_rel, base_ref)
    if base_raw is None:
        return False
    live_raw = _read_raw_utf8_no_bom_strip(repo_root, norm_rel)
    if live_raw is None:
        return False
    try:
        autocrlf = _uses_crlf_autocrlf(repo_root, norm_rel)
        cmp_base = base_raw.replace("\r\n", "\n") if autocrlf else base_raw
        cmp_live = live_raw.replace("\r\n", "\n") if autocrlf else live_raw
        if _is_strict_ratchet_tightening_only(config, norm_rel, cmp_base, cmp_live):
            return True
        base_norm = base_raw.removeprefix("\ufeff").replace("\r\n", "\n")
        live_norm = live_raw.removeprefix("\ufeff").replace("\r\n", "\n")
        return _is_exception_deletion_only(config, norm_rel, base_norm, live_norm)
    except (ValueError, TypeError, re.error, tomllib.TOMLDecodeError):
        return False
