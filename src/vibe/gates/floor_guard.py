"""Diff-scoped floor-guard gate for suppressions, evasion stubs, and test-floor regressions."""

import re
import time
from datetime import UTC, date, datetime
from pathlib import Path, PurePosixPath

from vibe.core import (
    ConfigError,
    Finding,
    GateResult,
    GitError,
    SafetyError,
    VibeConfig,
    ensure_within_root,
    get_unified_diff,
    list_untracked_files,
)
from vibe.gates.ratchets import active_floor_waiver_ids, evaluate_ratchets_and_exceptions

_GATE_ID = "floor-guard"
_BINARY_PROBE_BYTES = 8192
_UTF8_BOM = b"\xef\xbb\xbf"
_PROSE_SUFFIXES = frozenset({".md", ".txt", ".rst"})
_PYTHON_SUFFIXES = frozenset({".py", ".pyi"})
_JS_TS_SUFFIXES = frozenset({".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"})
_GO_SUFFIXES = frozenset({".go"})
_RUST_SUFFIXES = frozenset({".rs"})
_OCTAL_DIGITS = frozenset("01234567")
_SIMPLE_GIT_ESCAPES: dict[str, int] = {
    "a": 0x07,
    "b": 0x08,
    "f": 0x0C,
    "n": 0x0A,
    "r": 0x0D,
    "t": 0x09,
    "v": 0x0B,
    "\\": 0x5C,
    '"': 0x22,
}

_HUNK_HEADER_RE = re.compile(r"^@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
_TEST_DEF_RE = re.compile(r"^\s*(?:async\s+)?def\s+test_\w+\s*\(")
_ASSERT_LINE_RE = re.compile(r"^\s*assert\b")
_JS_TEST_DEF_RE = re.compile(r"^\s*(?:it|test)\s*\(")
_JS_ASSERT_LINE_RE = re.compile(r"\b(?:expect|assert)\s*[.(]")
_GO_TEST_DEF_RE = re.compile(r"^\s*func\s+Test\w+\s*\(")
_GO_ASSERT_LINE_RE = re.compile(r"\b(?:t\.(?:Error|Fatal|Fail)|assert\.|require\.)")
_RUST_TEST_DEF_RE = re.compile(r"^\s*#\[(?:tokio::)?test\]")
_RUST_ASSERT_LINE_RE = re.compile(r"\bassert(?:_eq|_ne)?!\s*\(")

# Pattern fragments avoid matching this module during self-hosted floor-guard runs.
_PY_SUPPRESSION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"#\s*" + "no" + r"qa\b", re.IGNORECASE),
    re.compile(r"#\s*" + "type" + r":\s*" + "ig" + r"nore\b", re.IGNORECASE),
    re.compile(r"#\s*" + "pragma" + r":\s*no\s+" + "cov" + r"er\b", re.IGNORECASE),
    re.compile(r"\bpytest\.mark\." + "sk" + r"ip\b"),
    re.compile(r"\bpytest\.mark\." + "xf" + r"ail\b"),
)
_JS_SUPPRESSION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bes" + "lint-dis" + r"able\b", re.IGNORECASE),
    re.compile(r"@" + "ts-ig" + r"nore\b", re.IGNORECASE),
    re.compile(r"@" + "ts-no" + r"check\b", re.IGNORECASE),
    re.compile(r"@" + "ts-ex" + r"pect-error\b", re.IGNORECASE),
    re.compile(r"\b(?:istan" + r"bul|c8|v8)\s+ig" + r"nore\b", re.IGNORECASE),
)
_JS_TEST_SUPPRESSION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\.(?:sk" + "ip|to" + r"do)\s*\("),
    re.compile(r"\bx(?:it|test|describe)\s*\("),
)
_GO_SUPPRESSION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"//\s*no" + r"lint\b", re.IGNORECASE),
    re.compile(r"\bt\.Sk" + r"ip(?:f|Now)?\s*\("),
)
_RUST_SUPPRESSION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"#!?\[al" + r"low\("),
    re.compile(r"#\[ig" + r"nore(?:\s*=|\])"),
)
_COMMON_SUPPRESSION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bno" + r"semgrep\b", re.IGNORECASE),
    re.compile(r"\bgit" + "leaks" + r":\s*al" + r"low\b", re.IGNORECASE),
)
_PY_EVASION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\braise\s+" + "Not" + "Implemented" + r"Error\b"),
    re.compile(r"^\s*except(?:\s+[^:]+)?:\s*" + "pa" + r"ss\s*(?:#.*)?$"),
)
_JS_EVASION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bthrow\s+new\s+Error\([^)]*not\s+" + r"implemented", re.IGNORECASE),
    re.compile(r"\bca" + r"tch\s*(?:\([^)]*\))?\s*\{\s*\}"),
)
_GO_EVASION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bpa" + r"nic\s*\(\s*[\"'`].*not\s+" + r"implemented", re.IGNORECASE),
)
_RUST_EVASION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(?:un" + "implemented|to" + r"do)!\s*\("),
)
_EXCEPT_HEADER_RE = re.compile(r"^\s*except(?:\s+[^:]+)?:\s*(?:#.*)?$")
_PASS_LINE_RE = re.compile(r"^\s*" + "pa" + r"ss\s*(?:#.*)?$")
_COMMENT_TEXT_RE = re.compile(r"(?:#|(?<!:)//|/\*)(.*)$")
_UNTAGGED_MARKER_RE = re.compile(
    r"\b(?:" + "TO" + "DO|" + "FIX" + r"ME)\b(?!\([A-Za-z0-9_#/-]+\))"
)


def _elapsed_ms(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)


def _decode_git_path(raw: str) -> str:
    """Decode git C-quoted path escapes to a UTF-8 string."""
    if len(raw) < 2 or not (raw.startswith('"') and raw.endswith('"')):
        return raw
    inner = raw[1:-1]
    buf = bytearray()
    idx = 0
    while idx < len(inner):
        ch = inner[idx]
        if ch == "\\" and idx + 1 < len(inner):
            nxt = inner[idx + 1]
            if (
                idx + 3 < len(inner)
                and nxt in _OCTAL_DIGITS
                and inner[idx + 2] in _OCTAL_DIGITS
                and inner[idx + 3] in _OCTAL_DIGITS
            ):
                val = int(inner[idx + 1 : idx + 4], 8)
                buf.append(val & 0xFF)
                idx += 4
                continue
            mapped = _SIMPLE_GIT_ESCAPES.get(nxt)
            if mapped is not None:
                buf.append(mapped)
            else:
                buf.extend(nxt.encode("utf-8"))
            idx += 2
            continue
        buf.extend(ch.encode("utf-8"))
        idx += 1
    return buf.decode("utf-8", errors="replace")


def _compile_floor_patterns(patterns: tuple[str, ...]) -> tuple[re.Pattern[str], ...]:
    compiled: list[re.Pattern[str]] = []
    for idx, raw in enumerate(patterns):
        try:
            compiled.append(re.compile(raw))
        except re.error as exc:
            raise ConfigError(
                f"Invalid regex at gates.floor_patterns[{idx}]: {exc}",
                fix="Fix the invalid regular expression in vibe.toml.",
            ) from exc
    return tuple(compiled)


def _parse_unified_diff(
    diff_text: str,
) -> tuple[dict[str, list[tuple[int, str]]], dict[str, list[str]]]:
    """Extract added (line_no, text) lines and removed lines keyed by POSIX path."""
    added: dict[str, list[tuple[int, str]]] = {}
    removed: dict[str, list[str]] = {}
    normalized = diff_text.replace("\r\n", "\n")

    old_path: str | None = None
    current_path: str | None = None
    new_line_no: int | None = None
    old_rem = 0
    new_rem = 0

    for line in normalized.split("\n"):
        if line.startswith("diff --git "):
            old_path = None
            current_path = None
            new_line_no = None
            old_rem = 0
            new_rem = 0
            continue

        if new_line_no is None:
            if line.startswith("--- "):
                src = _decode_git_path(line[4:])
                if src == "/dev/null":
                    old_path = None
                else:
                    if src.startswith("a/"):
                        src = src[2:]
                    old_path = src.replace("\\", "/")
                continue
            if line.startswith("+++ "):
                target = _decode_git_path(line[4:])
                if target == "/dev/null":
                    current_path = old_path
                else:
                    if target.startswith("b/"):
                        target = target[2:]
                    current_path = target.replace("\\", "/")
                continue
            if line.startswith("@@ ") and current_path is not None:
                match = _HUNK_HEADER_RE.match(line)
                if match is not None:
                    old_rem = int(match.group(1)) if match.group(1) is not None else 1
                    new_line_no = int(match.group(2))
                    new_rem = int(match.group(3)) if match.group(3) is not None else 1
                    if old_rem == 0 and new_rem == 0:
                        new_line_no = None
                continue
            continue

        if line.startswith("\\"):
            continue

        if current_path is None:
            new_line_no = None
            continue

        if line.startswith("+"):
            added.setdefault(current_path, []).append((new_line_no, line[1:]))
            new_line_no += 1
            if new_rem > 0:
                new_rem -= 1
        elif line.startswith("-"):
            removed.setdefault(current_path, []).append(line[1:])
            if old_rem > 0:
                old_rem -= 1
        elif line.startswith(" "):
            new_line_no += 1
            if old_rem > 0:
                old_rem -= 1
            if new_rem > 0:
                new_rem -= 1

        if old_rem == 0 and new_rem == 0:
            new_line_no = None

    return added, removed


def _collect_untracked_lines(repo_root: Path, added: dict[str, list[tuple[int, str]]]) -> None:
    """Append lines from non-ignored untracked text files into added."""
    for rel in list_untracked_files(repo_root):
        target = ensure_within_root(repo_root, Path(rel))
        if not target.is_file():
            continue
        try:
            raw = target.read_bytes()
        except OSError as exc:
            raise SafetyError(
                f"Cannot read untracked file {rel}: {exc}",
                fix="Verify the file exists and is readable.",
            ) from exc
        if b"\x00" in raw[:_BINARY_PROBE_BYTES]:
            continue
        if raw.startswith(_UTF8_BOM):
            raw = raw[len(_UTF8_BOM) :]
        text = raw.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
        if not text:
            continue
        lines = text[:-1].split("\n") if text.endswith("\n") else text.split("\n")
        bucket = added.setdefault(rel, [])
        for line_no, line in enumerate(lines, 1):
            bucket.append((line_no, line))


def _is_skipped_prose_or_config(rel: str) -> bool:
    posix = PurePosixPath(rel)
    return rel.lower() == "vibe.toml" or posix.suffix.lower() in _PROSE_SUFFIXES


def _source_language(rel: str) -> str | None:
    suffix = PurePosixPath(rel).suffix.lower()
    if suffix in _PYTHON_SUFFIXES:
        return "python"
    if suffix in _JS_TS_SUFFIXES:
        return "js"
    if suffix in _GO_SUFFIXES:
        return "go"
    if suffix in _RUST_SUFFIXES:
        return "rust"
    return None


def _is_test_file(rel: str) -> bool:
    posix = PurePosixPath(rel)
    name_lower = posix.name.lower()
    suffix = posix.suffix.lower()
    if suffix == ".py":
        return (
            rel.startswith("tests/")
            or name_lower.startswith("test_")
            or name_lower.endswith("_test.py")
        )
    if suffix in _JS_TS_SUFFIXES:
        return (
            ".test." in name_lower
            or ".spec." in name_lower
            or "__tests__" in posix.parts
        )
    if suffix in _GO_SUFFIXES:
        return name_lower.endswith("_test.go")
    if suffix in _RUST_SUFFIXES:
        # Rust unit tests commonly live inline inside src/*.rs under #[cfg(test)].
        return True
    return False


def _lang_patterns(
    lang: str | None,
) -> tuple[tuple[re.Pattern[str], ...], tuple[re.Pattern[str], ...]]:
    if lang == "python":
        return _PY_SUPPRESSION_PATTERNS, _PY_EVASION_PATTERNS
    if lang == "js":
        return _JS_SUPPRESSION_PATTERNS, _JS_EVASION_PATTERNS
    if lang == "go":
        return _GO_SUPPRESSION_PATTERNS, _GO_EVASION_PATTERNS
    if lang == "rust":
        return _RUST_SUPPRESSION_PATTERNS, _RUST_EVASION_PATTERNS
    return (), ()


def _test_floor_patterns(rel: str) -> tuple[re.Pattern[str], re.Pattern[str]] | None:
    lang = _source_language(rel)
    if lang == "python":
        return _TEST_DEF_RE, _ASSERT_LINE_RE
    if lang == "js":
        return _JS_TEST_DEF_RE, _JS_ASSERT_LINE_RE
    if lang == "go":
        return _GO_TEST_DEF_RE, _GO_ASSERT_LINE_RE
    if lang == "rust":
        return _RUST_TEST_DEF_RE, _RUST_ASSERT_LINE_RE
    return None


def _scan_added_lines(
    rel: str,
    lines: list[tuple[int, str]],
    custom_patterns: tuple[re.Pattern[str], ...],
) -> list[Finding]:
    """Scan added lines for suppressions and evasion stubs without echoing source text."""
    if _is_skipped_prose_or_config(rel):
        return []

    findings: list[Finding] = []
    lang = _source_language(rel)
    lang_suppressions, lang_evasions = _lang_patterns(lang)
    ordered = sorted(lines, key=lambda item: item[0])
    extra_test_suppressions = (
        _JS_TEST_SUPPRESSION_PATTERNS if lang == "js" and _is_test_file(rel) else ()
    )
    suppression_patterns = (
        *lang_suppressions,
        *extra_test_suppressions,
        *_COMMON_SUPPRESSION_PATTERNS,
        *custom_patterns,
    )

    prev_line_no: int | None = None
    prev_text = ""
    for line_no, text in ordered:
        if any(pattern.search(text) for pattern in suppression_patterns):
            findings.append(
                Finding(
                    path=rel,
                    line=line_no,
                    rule="new-suppression",
                    message="New suppression directive detected in diff",
                    fix="Fix the underlying issue instead of suppressing the check",
                )
            )
        if lang_evasions:
            is_single_evasion = any(pattern.search(text) for pattern in lang_evasions)
            is_multi_evasion = (
                lang == "python"
                and prev_line_no is not None
                and line_no == prev_line_no + 1
                and _EXCEPT_HEADER_RE.match(prev_text) is not None
                and _PASS_LINE_RE.match(text) is not None
            )
            if is_single_evasion or is_multi_evasion:
                findings.append(
                    Finding(
                        path=rel,
                        line=line_no if is_single_evasion else prev_line_no,
                        rule="evasion-stub",
                        message="New evasion stub detected in diff",
                        fix="Replace stub or pass-swallowing handler with real logic",
                    )
                )
        comment_match = _COMMENT_TEXT_RE.search(text)
        if comment_match is not None and _UNTAGGED_MARKER_RE.search(comment_match.group(1)):
            findings.append(
                Finding(
                    path=rel,
                    line=line_no,
                    rule="untagged-todo",
                    message="Untagged marker comment detected in diff",
                    fix="Add an owner or issue tag, or resolve the item",
                )
            )
        prev_line_no = line_no
        prev_text = text

    return findings


def _check_test_floor(
    added: dict[str, list[tuple[int, str]]],
    removed: dict[str, list[str]],
) -> list[Finding]:
    """Detect deleted test functions or net-reduced assertions in modified test files."""
    findings: list[Finding] = []
    for rel in sorted(removed):
        removed_lines = removed[rel]
        if not removed_lines or not _is_test_file(rel):
            continue
        floor_res = _test_floor_patterns(rel)
        if floor_res is None:
            continue
        test_def_re, assert_re = floor_res
        added_texts = [text for _, text in added.get(rel, ())]
        removed_tests = sum(1 for line in removed_lines if test_def_re.match(line))
        added_tests = sum(1 for line in added_texts if test_def_re.match(line))
        if added_tests < removed_tests:
            findings.append(
                Finding(
                    path=rel,
                    line=None,
                    rule="deleted-test",
                    message="Test function removed without replacement",
                    fix="Restore removed test function or replace with equivalent coverage",
                )
            )
        removed_asserts = sum(1 for line in removed_lines if assert_re.search(line))
        added_asserts = sum(1 for line in added_texts if assert_re.search(line))
        if added_asserts < removed_asserts:
            findings.append(
                Finding(
                    path=rel,
                    line=None,
                    rule="reduced-assertions",
                    message="Net reduction in test assertions detected",
                    fix="Restore assertions so test coverage does not regress",
                )
            )
    return findings


def _dedupe_findings(findings: list[Finding]) -> tuple[Finding, ...]:
    seen: set[tuple[str | None, int | None, str, str]] = set()
    unique: list[Finding] = []
    for finding in findings:
        key = (finding.path, finding.line, finding.rule, finding.message)
        if key in seen:
            continue
        seen.add(key)
        unique.append(finding)
    unique.sort(key=lambda item: (item.path or "", item.line or 0, item.rule, item.message))
    return tuple(unique)


def run_floor_guard(
    repo_root: Path,
    config: VibeConfig,
    *,
    base: str | None = None,
    today: date | None = None,
) -> GateResult:
    """Inspect diff hunks and untracked files for quality-floor regressions."""
    started = time.perf_counter()
    try:
        safe_root = ensure_within_root(repo_root, repo_root)
        custom_patterns = _compile_floor_patterns(config.gates.floor_patterns)
        diff_text = get_unified_diff(safe_root, base=base)
        added, removed = _parse_unified_diff(diff_text)
        _collect_untracked_lines(safe_root, added)

        raw_findings: list[Finding] = []
        for rel in sorted(added):
            raw_findings.extend(_scan_added_lines(rel, added[rel], custom_patterns))
        raw_findings.extend(_check_test_floor(added, removed))
        current_day = today if today is not None else datetime.now(UTC).date()
        waiver_ids = active_floor_waiver_ids(config, today=current_day)
        if waiver_ids:
            raw_findings = [
                finding
                for finding in raw_findings
                if f"floor:{finding.rule}:{finding.path or ''}" not in waiver_ids
            ]
        raw_findings.extend(
            evaluate_ratchets_and_exceptions(safe_root, config, base=base, today=current_day)
        )
        findings = _dedupe_findings(raw_findings)
    except (GitError, SafetyError, ConfigError) as exc:
        return GateResult(
            _GATE_ID,
            "error",
            _elapsed_ms(started),
            (
                Finding(
                    path=None,
                    line=None,
                    rule="floor-guard-error",
                    message=exc.message,
                    fix=exc.fix,
                ),
            ),
        )

    status = "fail" if findings else "pass"
    return GateResult(_GATE_ID, status, _elapsed_ms(started), findings)
