"""Pure DAG parsing, glob-overlap analysis, and status evaluation for .vibe/work plans."""

import os
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import TypeVar

from vibe.core.models import ConfigError

DAG_NONE_MARKERS = frozenset({"", "none", "-"})

_DAG_HEADER_RE = re.compile(
    r"^\s*-\s*\*\*(Depends-On|Owns):\*\*\s*(.*?)\s*$",
    re.IGNORECASE | re.MULTILINE,
)
_CONTROL_CHAR_RE = re.compile(r"[\x00-\x1f\x7f-\x9f]")
_SLASH_CODE = ord("/")
_MAX_CODEPOINT = 0x10FFFF
_ALL_NON_SLASH: tuple[tuple[int, int], ...] = (
    (0, _SLASH_CODE - 1),
    (_SLASH_CODE + 1, _MAX_CODEPOINT),
)

_Interval = tuple[int, int]
_CharClass = tuple[_Interval, ...]
_TokenT = TypeVar("_TokenT")


@dataclass(frozen=True, slots=True)
class DagNode:
    """Static DAG metadata extracted from a single .vibe/work item."""

    work_id: str
    base_status: str
    track: str
    depends_on: tuple[str, ...]
    owns: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class DagEvaluation:
    """Derived statuses and concurrent Owns overlap findings for a work DAG."""

    statuses: dict[str, str]
    overlap_issues: dict[str, list[tuple[str, str, str]]]


def _has_drive_prefix(value: str) -> bool:
    return len(value) >= 2 and value[0].isalpha() and value[1] == ":"


def _is_unsafe_rel_posix(value: str) -> bool:
    if (
        not value
        or _CONTROL_CHAR_RE.search(value) is not None
        or "\\" in value
        or value.startswith("/")
        or _has_drive_prefix(value)
        or Path(value).is_absolute()
        or PurePosixPath(value).is_absolute()
    ):
        return True
    parts = value.split("/")
    return "." in parts or ".." in parts


def validate_owns_glob(pattern: str, *, plan_rel: str) -> str:
    """Validate and normalize a repository-relative POSIX Owns path or glob."""
    cleaned = pattern.strip(" ")
    if _is_unsafe_rel_posix(cleaned) or cleaned.endswith("/"):
        raise ConfigError(
            f"work-owns-invalid: invalid Owns pattern in {plan_rel}",
            fix=(
                "Use a normalized repository-relative POSIX path or glob without "
                "'..', backslashes, drive prefixes, or trailing '/' (use 'dir/**')."
            ),
        )
    normalized: list[str] = []
    for seg in cleaned.split("/"):
        if not seg:
            continue
        if seg == "**" and normalized and normalized[-1] == "**":
            continue
        normalized.append(seg)
    if not normalized:
        raise ConfigError(
            f"work-owns-invalid: invalid Owns pattern in {plan_rel}",
            fix=(
                "Use a normalized repository-relative POSIX path or glob without "
                "'..', backslashes, drive prefixes, or trailing '/' (use 'dir/**')."
            ),
        )
    return "/".join(normalized)


def _validate_depends_on_target(target: str, *, plan_rel: str) -> str:
    cleaned = target.strip(" ")
    if _is_unsafe_rel_posix(cleaned):
        raise ConfigError(
            f"work-dag-unknown-dep: invalid Depends-On target in {plan_rel}",
            fix=(
                "Use normalized POSIX work IDs relative to .vibe/work/ "
                "(e.g. build/v0-2/slice-1-plan-dag)."
            ),
        )
    return PurePosixPath(cleaned).as_posix()


def parse_plan_dag_headers(
    stripped_text: str,
    *,
    work_id: str,
    plan_rel: str,
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Parse Depends-On and Owns bullet headers from comment/fence-stripped plan text."""
    _ = work_id
    depends_on: list[str] = []
    seen_deps: set[str] = set()
    owns: list[str] = []
    seen_owns: set[str] = set()

    for match in _DAG_HEADER_RE.finditer(stripped_text):
        key = match.group(1).lower()
        raw_value = match.group(2).strip()
        if raw_value.lower() in DAG_NONE_MARKERS:
            continue
        for token in raw_value.split(","):
            if key == "depends-on":
                item = _validate_depends_on_target(token, plan_rel=plan_rel)
                if item not in seen_deps:
                    seen_deps.add(item)
                    depends_on.append(item)
            else:
                item = validate_owns_glob(token, plan_rel=plan_rel)
                if item not in seen_owns:
                    seen_owns.add(item)
                    owns.append(item)

    return tuple(depends_on), tuple(owns)


def _merge_intervals(intervals: list[_Interval]) -> _CharClass:
    if not intervals:
        return ()
    intervals.sort()
    merged: list[_Interval] = [intervals[0]]
    for start, end in intervals[1:]:
        prev_start, prev_end = merged[-1]
        if start <= prev_end + 1:
            merged[-1] = (prev_start, max(prev_end, end))
        else:
            merged.append((start, end))
    return tuple(merged)


def _subtract_slash(intervals: _CharClass) -> _CharClass:
    out: list[_Interval] = []
    for start, end in intervals:
        if end < _SLASH_CODE or start > _SLASH_CODE:
            out.append((start, end))
        else:
            if start < _SLASH_CODE:
                out.append((start, _SLASH_CODE - 1))
            if end > _SLASH_CODE:
                out.append((_SLASH_CODE + 1, end))
    return tuple(out)


def _complement_non_slash(intervals: _CharClass) -> _CharClass:
    out: list[_Interval] = []
    cursor = 0
    for start, end in intervals:
        if cursor < start:
            out.append((cursor, start - 1))
        cursor = max(cursor, end + 1)
    if cursor <= _MAX_CODEPOINT:
        out.append((cursor, _MAX_CODEPOINT))
    return _subtract_slash(tuple(out))


def _compile_char_class(body: str, *, negated: bool) -> _CharClass:
    raw: list[_Interval] = []
    idx = 0
    length = len(body)
    while idx < length:
        if idx + 2 < length and body[idx + 1] == "-":
            lo, hi = ord(body[idx]), ord(body[idx + 2])
            if lo <= hi:
                raw.append((lo, hi))
            idx += 3
        else:
            code = ord(body[idx])
            raw.append((code, code))
            idx += 1
    merged = _merge_intervals(raw)
    if negated:
        return _complement_non_slash(merged)
    return _subtract_slash(merged)


def _compile_segment(segment: str) -> tuple[_CharClass | None, ...]:
    """Compile one POSIX glob segment into None (wildcard *) and char-class intervals."""
    tokens: list[_CharClass | None] = []
    idx = 0
    length = len(segment)
    while idx < length:
        ch = segment[idx]
        if ch == "*":
            if not tokens or tokens[-1] is not None:
                tokens.append(None)
            idx += 1
        elif ch == "?":
            tokens.append(_ALL_NON_SLASH)
            idx += 1
        elif ch == "[":
            pos = idx + 1
            negated = False
            if pos < length and segment[pos] == "!":
                negated = True
                pos += 1
            body_start = pos
            if pos < length and segment[pos] == "]":
                pos += 1
            while pos < length and segment[pos] != "]":
                pos += 1
            if pos >= length:
                code = ord("[")
                tokens.append(((code, code),))
                idx += 1
            else:
                tokens.append(_compile_char_class(segment[body_start:pos], negated=negated))
                idx = pos + 1
        else:
            code = ord(ch)
            tokens.append(((code, code),))
            idx += 1
    return tuple(tokens)


def _classes_overlap(cls_a: _CharClass, cls_b: _CharClass) -> bool:
    idx_a = 0
    idx_b = 0
    len_a = len(cls_a)
    len_b = len(cls_b)
    while idx_a < len_a and idx_b < len_b:
        start_a, end_a = cls_a[idx_a]
        start_b, end_b = cls_b[idx_b]
        if start_a <= end_b and start_b <= end_a:
            return True
        if end_a < end_b:
            idx_a += 1
        else:
            idx_b += 1
    return False


def _char_in_class(ch: str, cls: _CharClass) -> bool:
    code = ord(ch)
    return any(start <= code <= end for start, end in cls)


def _split_pattern_segments(pattern: str) -> tuple[str, ...]:
    segments: list[str] = []
    for seg in pattern.split("/"):
        if not seg:
            continue
        if seg == "**" and segments and segments[-1] == "**":
            continue
        segments.append(seg)
    return tuple(segments)


def _wildcard_sequences_overlap(
    seq_a: Sequence[_TokenT | None],
    seq_b: Sequence[_TokenT | None],
    matchable_a: Sequence[bool],
    matchable_b: Sequence[bool],
    item_overlap: Callable[[_TokenT, _TokenT], bool],
) -> bool:
    len_a = len(seq_a)
    len_b = len(seq_b)
    dp = [[False] * (len_b + 1) for _ in range(len_a + 1)]
    dp[len_a][len_b] = True

    for i in range(len_a, -1, -1):
        for j in range(len_b, -1, -1):
            if i == len_a and j == len_b:
                continue
            item_a = seq_a[i] if i < len_a else None
            item_b = seq_b[j] if j < len_b else None
            if i < len_a and item_a is None:
                dp[i][j] = dp[i + 1][j] or (j < len_b and matchable_b[j] and dp[i][j + 1])
            elif j < len_b and item_b is None:
                dp[i][j] = dp[i][j + 1] or (i < len_a and matchable_a[i] and dp[i + 1][j])
            elif i < len_a and j < len_b and item_a is not None and item_b is not None:
                dp[i][j] = item_overlap(item_a, item_b) and dp[i + 1][j + 1]

    return dp[0][0]


def _segments_overlap(
    seg_a: tuple[_CharClass | None, ...],
    seg_b: tuple[_CharClass | None, ...],
) -> bool:
    matchable_a = [tok is None or bool(tok) for tok in seg_a]
    matchable_b = [tok is None or bool(tok) for tok in seg_b]
    return _wildcard_sequences_overlap(seg_a, seg_b, matchable_a, matchable_b, _classes_overlap)


def _segment_matches(text: str, tokens: tuple[_CharClass | None, ...]) -> bool:
    len_t = len(text)
    len_p = len(tokens)
    dp = [[False] * (len_p + 1) for _ in range(len_t + 1)]
    dp[len_t][len_p] = True

    for i in range(len_t, -1, -1):
        for j in range(len_p - 1, -1, -1):
            tok = tokens[j]
            if tok is None:
                dp[i][j] = dp[i][j + 1] or (i < len_t and dp[i + 1][j])
            elif i < len_t:
                dp[i][j] = _char_in_class(text[i], tok) and dp[i + 1][j + 1]

    return dp[0][0]


def glob_matches_path(rel_path: str, pattern: str) -> bool:
    """Return True when a repository-relative POSIX path matches a glob pattern."""
    norm_path = rel_path.lower() if os.name == "nt" else rel_path
    norm_pattern = pattern.lower() if os.name == "nt" else pattern
    path_segs = tuple(seg for seg in norm_path.split("/") if seg)
    pat_segs = _split_pattern_segments(norm_pattern)
    if not path_segs or not pat_segs:
        return False

    len_r = len(path_segs)
    len_p = len(pat_segs)
    compiled = [None if seg == "**" else _compile_segment(seg) for seg in pat_segs]
    dp = [[False] * (len_p + 1) for _ in range(len_r + 1)]
    dp[len_r][len_p] = True

    for i in range(len_r, -1, -1):
        for j in range(len_p - 1, -1, -1):
            tok = compiled[j]
            if tok is None:
                dp[i][j] = dp[i][j + 1] or (i < len_r and dp[i + 1][j])
            elif i < len_r:
                dp[i][j] = _segment_matches(path_segs[i], tok) and dp[i + 1][j + 1]

    return dp[0][0]


def globs_lexically_overlap(pat_a: str, pat_b: str) -> bool:
    """Return True when two POSIX glob patterns can match a common path."""
    norm_a = pat_a.lower() if os.name == "nt" else pat_a
    norm_b = pat_b.lower() if os.name == "nt" else pat_b
    segs_a = _split_pattern_segments(norm_a)
    segs_b = _split_pattern_segments(norm_b)
    if not segs_a or not segs_b:
        return False

    compiled_a: list[tuple[_CharClass | None, ...] | None] = [
        None if seg == "**" else _compile_segment(seg) for seg in segs_a
    ]
    compiled_b: list[tuple[_CharClass | None, ...] | None] = [
        None if seg == "**" else _compile_segment(seg) for seg in segs_b
    ]
    matchable_a = [
        seg is None or all(tok is None or bool(tok) for tok in seg) for seg in compiled_a
    ]
    matchable_b = [
        seg is None or all(tok is None or bool(tok) for tok in seg) for seg in compiled_b
    ]
    return _wildcard_sequences_overlap(
        compiled_a,
        compiled_b,
        matchable_a,
        matchable_b,
        _segments_overlap,
    )


def _detect_cycles(deps_by_id: dict[str, tuple[str, ...]]) -> None:
    color: dict[str, int] = {}
    for start_id in sorted(deps_by_id):
        if color.get(start_id, 0) != 0:
            continue
        color[start_id] = 1
        path: list[str] = [start_id]
        stack: list[tuple[str, int]] = [(start_id, 0)]
        while stack:
            node_id, dep_idx = stack[-1]
            deps = deps_by_id[node_id]
            if dep_idx >= len(deps):
                stack.pop()
                path.pop()
                color[node_id] = 2
                continue
            stack[-1] = (node_id, dep_idx + 1)
            dep = deps[dep_idx]
            state = color.get(dep, 0)
            if state == 1:
                cycle_start = path.index(dep)
                cycle = [*path[cycle_start:], dep]
                raise ConfigError(
                    f"work-dag-cycle: dependency cycle detected ({' -> '.join(cycle)})",
                    fix="Remove the cycle from Depends-On headers in .vibe/work/ plan.md files.",
                )
            if state == 0:
                color[dep] = 1
                path.append(dep)
                stack.append((dep, 0))


def evaluate_work_dag(
    nodes: Sequence[DagNode],
    *,
    repo_files: Sequence[str] = (),
) -> DagEvaluation:
    """Validate dependencies, derive READY/BLOCKED statuses, and detect Owns overlaps."""
    sorted_nodes = sorted(nodes, key=lambda node: node.work_id)
    known_ids = {node.work_id for node in sorted_nodes}
    base_by_id = {node.work_id: node.base_status for node in sorted_nodes}
    normalized_owns: dict[str, tuple[str, ...]] = {}
    deps_by_id: dict[str, tuple[str, ...]] = {}

    for node in sorted_nodes:
        for dep in node.depends_on:
            if dep not in known_ids:
                if _is_unsafe_rel_posix(dep):
                    raise ConfigError(
                        f"work-dag-unknown-dep: invalid Depends-On target in {node.work_id}",
                        fix="Update Depends-On to reference an existing .vibe/work/ item ID.",
                    )
                raise ConfigError(
                    f"work-dag-unknown-dep: {node.work_id} depends on unknown work item '{dep}'",
                    fix="Update Depends-On to reference an existing .vibe/work/ item ID.",
                )
        deps_by_id[node.work_id] = tuple(sorted(set(node.depends_on)))
        owns = [validate_owns_glob(pat, plan_rel=node.work_id) for pat in node.owns]
        normalized_owns[node.work_id] = tuple(dict.fromkeys(owns))

    _detect_cycles(deps_by_id)

    depended_on = {dep for deps in deps_by_id.values() for dep in deps}
    statuses: dict[str, str] = {}
    for node in sorted_nodes:
        participates = bool(
            node.depends_on or normalized_owns[node.work_id] or node.work_id in depended_on
        )
        if node.track != "debug" and node.base_status == "PENDING" and participates:
            all_done = all(base_by_id[dep] == "DONE" for dep in node.depends_on)
            statuses[node.work_id] = "READY" if all_done else "BLOCKED"
        else:
            statuses[node.work_id] = node.base_status

    concurrent = [
        node
        for node in sorted_nodes
        if statuses[node.work_id] in {"READY", "IN_PROGRESS"} and normalized_owns[node.work_id]
    ]
    overlap_issues: dict[str, list[tuple[str, str, str]]] = {}
    fix = "Assign disjoint Owns patterns or declare Depends-On ordering"
    for idx, node_a in enumerate(concurrent):
        for node_b in concurrent[idx + 1 :]:
            for pat_a in normalized_owns[node_a.work_id]:
                for pat_b in normalized_owns[node_b.work_id]:
                    overlaps = globs_lexically_overlap(pat_a, pat_b) or any(
                        glob_matches_path(path, pat_a) and glob_matches_path(path, pat_b)
                        for path in repo_files
                    )
                    if not overlaps:
                        continue
                    overlap_issues.setdefault(node_a.work_id, []).append(
                        (
                            "work-owns-overlap",
                            f"Owns pattern '{pat_a}' overlaps with {node_b.work_id} ('{pat_b}')",
                            fix,
                        )
                    )
                    overlap_issues.setdefault(node_b.work_id, []).append(
                        (
                            "work-owns-overlap",
                            f"Owns pattern '{pat_b}' overlaps with {node_a.work_id} ('{pat_a}')",
                            fix,
                        )
                    )

    return DagEvaluation(statuses=statuses, overlap_issues=overlap_issues)
