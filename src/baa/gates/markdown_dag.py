"""Markdown link, anchor, 5-layer one-way DAG, cycle, budget, and hygiene check."""

from __future__ import annotations

import os
import re
import time
from pathlib import Path, PurePosixPath
from urllib.parse import unquote

from baa.core import (
    CAMP_DIR_REL_PATH,
    GOAT_DIR,
    LITERATURE_ARCHIVE_REL_PATHS,
    BaaConfig,
    ConfigError,
    Finding,
    GateResult,
    GitError,
    SafetyError,
    elapsed_ms,
    ensure_within_root,
    list_repo_files,
    read_text_utf8,
)

_CHECK_ID = "markdown-dag"
_EXTERNAL_SCHEMES = ("http://", "https://", "mailto:", "tel:", "data:")

_FENCE_MARKER_RE = re.compile(r"(`{3,}|~{3,})")
_LIST_ITEM_RE = re.compile(r"^( *)((?:[-*+]|\d+[.)])\s+)")
_ATX_HEADING_RE = re.compile(r"^ {0,3}#{1,6}\s+(.+?)(?:\s+#+)?\s*$")
_ATX_H2_RE = re.compile(r"^ {0,3}##\s+(.+?)(?:\s+#+)?\s*$")
_INLINE_LINK_RE = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_MD_LINK_RE = re.compile(r"(?<!!)\[[^\]]*\]\(([^)]+)\)")
_LINK_TITLE_RE = re.compile(r"""\s+(?:"[^"]*"|'[^']*')\s*$""")
_SLUG_DROP_RE = re.compile(r"[^\w\s-]")
_WHITESPACE_RE = re.compile(r"\s")
_RFC_STATUS_RE = re.compile(r"^\s*-\s*\*\*Status:\*\*", re.IGNORECASE)
_ADR_DATE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})-")

_ALLOWED_TARGETS: dict[str, frozenset[str]] = {
    "README": frozenset({"AGENTS", "OTHER"}),
    "AGENTS": frozenset({"TRAIL", "LAWS", "LEGEND"}),
    "TRAIL": frozenset({"LAWS", "LEGEND", "CRAFT"}),
    "LAWS": frozenset({"LEGEND", "CRAFT"}),
    "LEGEND": frozenset(),
    "CRAFT": frozenset(),
    "SPEC_RELEASE": frozenset({"SPEC_FEATURE", "ADR"}),
    "SPEC_FEATURE": frozenset({"SPEC_FEATURE", "ADR", "CRAFT"}),
    "BRIEF": frozenset({"BRIEF", "SPEC_FEATURE", "ADR", "LIT_SURVEY", "LIT_FINDING", "CRAFT"}),
    "ADR": frozenset({"ADR", "LIT_SURVEY", "LIT_FINDING", "RFC_PROMOTED"}),
    "LIT_SURVEY": frozenset({"LIT_SURVEY", "LIT_FINDING"}),
    "LIT_FINDING": frozenset(),
    "RFC_PROMOTED": frozenset(),
    "RFC_REJECTED": frozenset(),
    "RFC_THREAD": frozenset(),
    "RFC_OPEN": frozenset(),
    "TRACKS": frozenset(
        {"SPEC_RELEASE", "SPEC_FEATURE", "BRIEF", "ADR", "LIT_SURVEY", "LIT_FINDING", "CRAFT"}
    ),
    "OTHER": frozenset({"OTHER", "README", "AGENTS"}),
}
_LEAF_CATEGORIES = frozenset({"LEGEND", "CRAFT", "RFC_PROMOTED", "RFC_REJECTED", "LIT_FINDING"})


def _is_skipped_path(rel: str) -> bool:
    return (
        rel == CAMP_DIR_REL_PATH
        or rel.startswith(f"{CAMP_DIR_REL_PATH}/")
        or any(
            rel == prefix or rel.startswith(f"{prefix}/")
            for prefix in LITERATURE_ARCHIVE_REL_PATHS
        )
    )


def _expand_leading_tabs(line: str) -> tuple[int, int]:
    col = 0
    idx = 0
    while idx < len(line):
        ch = line[idx]
        if ch == " ":
            col += 1
            idx += 1
        elif ch == "\t":
            col += 4 - (col % 4)
            idx += 1
        else:
            break
    return col, idx


def _is_escaped(text: str, index: int) -> bool:
    backslashes = 0
    pos = index - 1
    while pos >= 0 and text[pos] == "\\":
        backslashes += 1
        pos -= 1
    return backslashes % 2 == 1


def _find_closing_backticks(line: str, start: int, tick_len: int) -> int:
    pos = start
    length = len(line)
    while pos < length:
        if line[pos] != "`":
            pos += 1
            continue
        end = pos
        while end < length and line[end] == "`":
            end += 1
        if end - pos == tick_len:
            return pos
        pos = end
    return -1


def _strip_comments_on_line(line: str, in_comment: bool) -> tuple[str, bool]:
    if not in_comment and "<!--" not in line:
        return line, False
    out: list[str] = []
    pos = 0
    length = len(line)
    while pos < length:
        if in_comment:
            end = line.find("-->", pos)
            if end == -1:
                out.append(" " * (length - pos))
                pos = length
            else:
                out.append(" " * (end + 3 - pos))
                pos = end + 3
                in_comment = False
            continue
        if line[pos] == "`" and not _is_escaped(line, pos):
            run_end = pos
            while run_end < length and line[run_end] == "`":
                run_end += 1
            tick_len = run_end - pos
            close = _find_closing_backticks(line, run_end, tick_len)
            if close == -1:
                out.append(line[pos:run_end])
                pos = run_end
            else:
                out.append(line[pos : close + tick_len])
                pos = close + tick_len
            continue
        if line.startswith("<!-->", pos):
            out.append("     ")
            pos += 5
            continue
        if line.startswith("<!--->", pos):
            out.append("      ")
            pos += 6
            continue
        if line.startswith("<!--", pos):
            end = line.find("-->", pos + 4)
            if end == -1:
                out.append(" " * (length - pos))
                pos = length
                in_comment = True
            else:
                out.append(" " * (end + 3 - pos))
                pos = end + 3
            continue
        out.append(line[pos])
        pos += 1
    return "".join(out), in_comment


def _scan_markdown_lines(text: str) -> tuple[list[str], int | None]:
    """Strip fenced code blocks and HTML comments; return (lines, unclosed_fence_line)."""
    cleaned: list[str] = []
    list_indents: list[int] = []
    fence_char: str | None = None
    fence_len = 0
    fence_indent = 0
    fence_open_line: int | None = None
    in_comment = False

    for line_no, line in enumerate(text.splitlines(), start=1):
        if fence_char is not None:
            leading_col, prefix_len = _expand_leading_tabs(line)
            if fence_indent <= leading_col <= fence_indent + 3:
                tail = line[prefix_len:]
                run_len = len(tail) - len(tail.lstrip(fence_char))
                if run_len >= fence_len and tail[run_len:].strip() == "":
                    fence_char = None
                    fence_len = 0
                    fence_indent = 0
                    fence_open_line = None
            cleaned.append("")
            continue

        if in_comment:
            sanitized, in_comment = _strip_comments_on_line(line, True)
            cleaned.append(sanitized)
            continue

        if line.strip() == "":
            cleaned.append(line)
            continue

        leading_col, prefix_len = _expand_leading_tabs(line)
        list_match = _LIST_ITEM_RE.match(line)
        if list_match is not None:
            while list_indents and leading_col < list_indents[-1]:
                list_indents.pop()
            base_indent = list_indents[-1] if list_indents else 0
            if leading_col <= base_indent + 3:
                list_indents.append(len(list_match.group(0)))
            sanitized, in_comment = _strip_comments_on_line(line, False)
            cleaned.append(sanitized)
            continue

        while list_indents and leading_col < list_indents[-1]:
            list_indents.pop()
        base_indent = list_indents[-1] if list_indents else 0
        if leading_col <= base_indent + 3:
            fence_match = _FENCE_MARKER_RE.match(line[prefix_len:])
            if fence_match is not None:
                marker = fence_match.group(1)
                rest = line[prefix_len + fence_match.end() :]
                if marker[0] != "`" or "`" not in rest:
                    fence_char = marker[0]
                    fence_len = len(marker)
                    fence_indent = leading_col
                    fence_open_line = line_no
                    cleaned.append("")
                    continue
        sanitized, in_comment = _strip_comments_on_line(line, False)
        cleaned.append(sanitized)

    unclosed = fence_open_line if fence_char is not None else None
    return cleaned, unclosed


def _strip_inline_code(line: str) -> str:
    if "`" not in line:
        return line
    out: list[str] = []
    pos = 0
    length = len(line)
    while pos < length:
        if line[pos] != "`" or _is_escaped(line, pos):
            out.append(line[pos])
            pos += 1
            continue
        end = pos
        while end < length and line[end] == "`":
            end += 1
        tick_len = end - pos
        close = _find_closing_backticks(line, end, tick_len)
        if close == -1:
            out.append(line[pos:end])
            pos = end
        else:
            out.append(" " * (close + tick_len - pos))
            pos = close + tick_len
    return "".join(out)


def _slugify_heading(raw_heading: str) -> str:
    cleaned = _INLINE_LINK_RE.sub(r"\1", raw_heading)
    cleaned = cleaned.replace("`", "").replace("*", "")
    cleaned = _SLUG_DROP_RE.sub("", cleaned.lower()).strip()
    return _WHITESPACE_RE.sub("-", cleaned)


def _extract_heading_slugs(non_fenced_lines: list[str]) -> set[str]:
    slugs: set[str] = set()
    counts: dict[str, int] = {}
    for line in non_fenced_lines:
        match = _ATX_HEADING_RE.match(line)
        if match is None:
            continue
        base = _slugify_heading(match.group(1))
        if not base:
            continue
        count = counts.get(base, 0)
        candidate = base if count == 0 else f"{base}-{count}"
        while candidate in slugs:
            count += 1
            candidate = f"{base}-{count}"
        counts[base] = count + 1
        slugs.add(candidate)
    return slugs


def _extract_h2_titles(non_fenced_lines: list[str]) -> set[str]:
    titles: set[str] = set()
    for line in non_fenced_lines:
        match = _ATX_H2_RE.match(line)
        if match is not None:
            titles.add(match.group(1).strip())
    return titles


def _clean_link_target(raw_inside: str) -> str:
    stripped = raw_inside.strip()
    if stripped.startswith("<") and ">" in stripped:
        return stripped[1 : stripped.index(">")].strip()
    return _LINK_TITLE_RE.sub("", stripped).strip()


def _is_lexically_within(root: Path, candidate: Path) -> bool:
    try:
        common = os.path.commonpath(
            [os.path.normcase(str(root)), os.path.normcase(str(candidate))]
        )
    except ValueError:
        return False
    return common == os.path.normcase(str(root))


def _canonical_on_disk_rel(
    safe_root: Path,
    rel: str,
    dir_cache: dict[Path, tuple[frozenset[str], dict[str, str]]],
) -> str | None:
    """Resolve exact on-disk casing for rel using cached directory listings."""
    if not rel or rel == ".":
        return rel
    current = safe_root
    canonical_parts: list[str] = []
    for part in PurePosixPath(rel).parts:
        cached = dir_cache.get(current)
        if cached is None:
            try:
                exact_names = frozenset(entry.name for entry in os.scandir(current))
            except OSError:
                return None
            lower_map: dict[str, str] = {}
            for name in sorted(exact_names):
                lower_map.setdefault(name.lower(), name)
            cached = (exact_names, lower_map)
            dir_cache[current] = cached
        exact_names, lower_map = cached
        if part in exact_names:
            actual = part
        else:
            actual = lower_map.get(part.lower())
            if actual is None:
                return None
        canonical_parts.append(actual)
        current = current / actual
    return "/".join(canonical_parts)


def _walk_goat_markdown(safe_root: Path) -> list[str]:
    """Walk goat/ safely (excluding camp/ and literature/archive/) for --local docs."""
    goat_dir = ensure_within_root(safe_root, safe_root / GOAT_DIR)
    if not goat_dir.exists() or not goat_dir.is_dir():
        return []
    found: list[str] = []

    def visit(directory: Path) -> None:
        for entry in sorted(directory.iterdir(), key=lambda path: path.name):
            checked = ensure_within_root(safe_root, entry)
            rel = checked.relative_to(safe_root).as_posix()
            if _is_skipped_path(rel):
                continue
            if checked.is_dir():
                visit(checked)
            elif checked.is_file() and rel.lower().endswith(".md"):
                found.append(rel)

    visit(goat_dir)
    return found


def _categorize_path(
    rel: str,
    *,
    specs: bool = True,
    briefs: bool = False,
    literature: bool = False,
) -> str:
    """Classify a repo-relative POSIX path into the unified capability-gated Markdown DAG."""
    norm = rel.replace("\\", "/")
    lower = norm.lower()
    if lower == "readme.md":
        return "README"
    if lower == "agents.md":
        return "AGENTS"
    if norm == "goat/TRAIL.md":
        return "TRAIL"
    if norm == "goat/LAWS.md":
        return "LAWS"
    if norm == "goat/LEGEND.md":
        return "LEGEND"
    if norm == "goat/craft" or norm.startswith("goat/craft/"):
        return "CRAFT"
    if briefs and (norm == "goat/map/briefs" or norm.startswith("goat/map/briefs/")):
        return "BRIEF"
    if literature:
        if norm in {"literature/surveys", "goat/literature/surveys"} or norm.startswith(
            ("literature/surveys/", "goat/literature/surveys/")
        ):
            return "LIT_SURVEY"
        if norm in {"literature/findings", "goat/literature/findings"} or norm.startswith(
            ("literature/findings/", "goat/literature/findings/")
        ):
            return "LIT_FINDING"
    if specs:
        if norm == "goat/map/specs/releases" or norm.startswith("goat/map/specs/releases/"):
            return "SPEC_RELEASE"
        if norm == "goat/map/specs" or norm.startswith("goat/map/specs/"):
            return "SPEC_FEATURE"
    if norm == "goat/map/adrs" or norm.startswith("goat/map/adrs/"):
        return "ADR"
    if norm == "goat/map/rfcs/threads" or norm.startswith("goat/map/rfcs/threads/"):
        return "RFC_THREAD"
    if norm == "goat/map/rfcs/open" or norm.startswith("goat/map/rfcs/open/"):
        return "RFC_OPEN"
    if norm == "goat/map/rfcs/promoted" or norm.startswith("goat/map/rfcs/promoted/"):
        return "RFC_PROMOTED"
    if norm == "goat/map/rfcs/rejected" or norm.startswith("goat/map/rfcs/rejected/"):
        return "RFC_REJECTED"
    if norm == "goat/tracks" or norm.startswith("goat/tracks/"):
        return "TRACKS"
    return "OTHER"


def _track_item_root(rel: str) -> str | None:
    parts = PurePosixPath(rel).parts
    if len(parts) >= 4 and parts[0] == "goat" and parts[1] == "tracks":
        return "/".join(parts[:4])
    return None


def _is_dag_governed_target(target_rel: str, is_dir: bool) -> bool:
    if target_rel.lower().endswith(".md"):
        return True
    return is_dir and (
        target_rel == GOAT_DIR
        or target_rel.startswith(f"{GOAT_DIR}/")
        or target_rel == "literature"
        or target_rel.startswith("literature/")
    )


def _check_dag_edge(
    *,
    src_rel: str,
    src_cat: str,
    target_rel: str,
    target_is_dir: bool,
    line_no: int,
    raw_target: str,
    specs: bool,
    briefs: bool,
    literature: bool,
    findings: list[Finding],
) -> None:
    """Validate one local Markdown link against the unified capability-gated DAG."""
    if any(
        target_rel == prefix or target_rel.startswith(f"{prefix}/")
        for prefix in LITERATURE_ARCHIVE_REL_PATHS
    ):
        findings.append(
            Finding(
                path=src_rel,
                line=line_no,
                rule="dag-lit-archive-link",
                message=f"Link into literature archive directory is forbidden: {raw_target}",
                fix="Link to a note under literature/findings/ or use backticks",
            )
        )
        return

    if src_cat in _LEAF_CATEGORIES:
        findings.append(
            Finding(
                path=src_rel,
                line=line_no,
                rule="dag-forbidden-link",
                message=f"Leaf document ({src_cat}) must not link out: {raw_target}",
                fix="Remove the Markdown link or use inline backticks for path mentions",
            )
        )
        return

    if target_rel == src_rel:
        return

    target_cat = _categorize_path(
        target_rel, specs=specs, briefs=briefs, literature=literature
    )
    if target_cat == "RFC_OPEN" and src_cat != "RFC_OPEN":
        findings.append(
            Finding(
                path=src_rel,
                line=line_no,
                rule="dag-rfc-open-link",
                message=f"Link into quarantined rfcs/open/ is forbidden: {raw_target}",
                fix="Remove the link or promote the RFC through an ADR first",
            )
        )
        return

    if target_cat == "RFC_THREAD" and src_cat not in {"RFC_OPEN", "RFC_THREAD"}:
        findings.append(
            Finding(
                path=src_rel,
                line=line_no,
                rule="dag-rfc-thread-link",
                message=f"Link into quarantined rfcs/threads/ is forbidden: {raw_target}",
                fix="Remove the link or reference the thread path in inline backticks",
            )
        )
        return

    if target_cat == "TRACKS" and src_cat != "TRACKS":
        findings.append(
            Finding(
                path=src_rel,
                line=line_no,
                rule="dag-tracks-inbound-link",
                message=(
                    f"Link from outside goat/tracks/ into goat/tracks/ is forbidden: {raw_target}"
                ),
                fix="Use backticks when mentioning goat/tracks/ instead of a Markdown link",
            )
        )
        return

    if not _is_dag_governed_target(target_rel, target_is_dir):
        return

    if src_cat == "TRACKS" and target_cat == "TRACKS":
        src_root = _track_item_root(src_rel)
        tgt_root = _track_item_root(target_rel)
        if src_root is not None and src_root == tgt_root:
            return
        findings.append(
            Finding(
                path=src_rel,
                line=line_no,
                rule="dag-forbidden-link",
                message=f"Cross-track-item link is forbidden: {raw_target}",
                fix="Reference another track item by ID in Depends-On instead of linking",
            )
        )
        return

    if src_cat == "RFC_OPEN":
        if target_cat in {"RFC_OPEN", "RFC_THREAD"}:
            return
        findings.append(
            Finding(
                path=src_rel,
                line=line_no,
                rule="dag-forbidden-link",
                message=f"Quarantined RFC must not link to canonical doc: {raw_target}",
                fix="Use inline backticks instead of Markdown links inside rfcs/open/",
            )
        )
        return

    if src_cat == "RFC_THREAD":
        if target_cat == "RFC_THREAD":
            return
        findings.append(
            Finding(
                path=src_rel,
                line=line_no,
                rule="dag-forbidden-link",
                message=(
                    f"Quarantined discussion thread must not link to canonical doc: {raw_target}"
                ),
                fix="Use inline backticks instead of Markdown links inside rfcs/threads/",
            )
        )
        return

    allowed = _ALLOWED_TARGETS.get(src_cat, frozenset())
    if target_cat not in allowed:
        findings.append(
            Finding(
                path=src_rel,
                line=line_no,
                rule="dag-forbidden-link",
                message=f"DAG forbids {src_cat} -> {target_cat} link: {raw_target}",
                fix="Follow one-way layer order or mention the path in backticks",
            )
        )
        return

    if src_cat == "ADR" and target_cat == "ADR":
        src_match = _ADR_DATE_RE.match(PurePosixPath(src_rel).name)
        tgt_match = _ADR_DATE_RE.match(PurePosixPath(target_rel).name)
        if src_match is not None and tgt_match is not None:
            if tgt_match.group(1) > src_match.group(1):
                findings.append(
                    Finding(
                        path=src_rel,
                        line=line_no,
                        rule="dag-adr-order",
                        message=f"ADR may only link to same or older dated ADRs: {raw_target}",
                        fix="Link only to ADRs with the same or older date",
                    )
                )


def _detect_cycles(graph: dict[str, list[tuple[str, int]]]) -> list[Finding]:
    """Detect directed cycles in the .md -> .md graph using deterministic 3-color DFS."""
    color: dict[str, int] = {}
    stack: list[str] = []
    seen_cycles: set[tuple[str, ...]] = set()
    findings: list[Finding] = []

    def dfs(node: str) -> None:
        color[node] = 1
        stack.append(node)
        for target, line_no in graph.get(node, ()):
            state = color.get(target, 0)
            if state == 1:
                idx = stack.index(target)
                cycle = (*stack[idx:], target)
                # Normalize rotation so each cycle is reported once.
                body = cycle[:-1]
                min_idx = min(range(len(body)), key=lambda i: body[i])
                signature = body[min_idx:] + body[:min_idx]
                if signature not in seen_cycles:
                    seen_cycles.add(signature)
                    chain = " -> ".join(cycle)
                    findings.append(
                        Finding(
                            path=node,
                            line=line_no,
                            rule="dag-cycle",
                            message=f"Markdown reference cycle detected: {chain}",
                            fix="Break the cycle by removing the upward or reciprocal link",
                        )
                    )
            elif state == 0 and target in graph:
                dfs(target)
        stack.pop()
        color[node] = 2

    for node in sorted(graph):
        if color.get(node, 0) == 0:
            dfs(node)
    return findings


def _check_core_budgets(
    safe_root: Path,
    config: BaaConfig,
    docs: dict[str, str],
    findings: list[Finding],
) -> None:
    max_bytes = config.budgets.max_bytes
    targets = (
        ("AGENTS.md", config.budgets.agents_max_lines),
        ("goat/LAWS.md", config.budgets.laws_max_lines),
        ("goat/TRAIL.md", config.budgets.trail_max_lines),
        ("goat/LEGEND.md", config.budgets.legend_max_lines),
    )
    for rel, max_lines in targets:
        if rel not in docs:
            continue
        line_count = len(docs[rel].splitlines())
        if line_count > max_lines:
            findings.append(
                Finding(
                    path=rel,
                    line=None,
                    rule="doc-budget-lines",
                    message=f"Core doc exceeds line budget ({line_count} > {max_lines})",
                    fix="Trim this file and move topic details to goat/craft/",
                )
            )
        byte_count = ensure_within_root(safe_root, Path(rel)).stat().st_size
        if byte_count > max_bytes:
            findings.append(
                Finding(
                    path=rel,
                    line=None,
                    rule="doc-budget-bytes",
                    message=f"Core doc exceeds byte budget ({byte_count} > {max_bytes})",
                    fix="Trim this file and move topic details to goat/craft/",
                )
            )


def _check_doc_hygiene(
    rel: str,
    non_fenced_lines: list[str],
    *,
    specs: bool,
    literature: bool,
    findings: list[Finding],
) -> None:
    h2_titles = _extract_h2_titles(non_fenced_lines)
    if rel.startswith("goat/map/rfcs/"):
        for line_no, line in enumerate(non_fenced_lines, start=1):
            if _RFC_STATUS_RE.match(line) is not None:
                findings.append(
                    Finding(
                        path=rel,
                        line=line_no,
                        rule="rfc-status-line",
                        message="RFC file must not contain a Status metadata line",
                        fix="Remove '- **Status:**'; folder location is the sole status",
                    )
                )
    if rel.startswith("goat/map/adrs/"):
        if "Decision" not in h2_titles:
            findings.append(
                Finding(
                    path=rel,
                    line=None,
                    rule="adr-missing-section",
                    message="ADR file is missing required section: ## Decision",
                    fix="Add a '## Decision' heading to the ADR file",
                )
            )
    if specs and rel.startswith("goat/map/specs/features/"):
        if "Acceptance Criteria" not in h2_titles:
            findings.append(
                Finding(
                    path=rel,
                    line=None,
                    rule="spec-missing-section",
                    message="Feature spec is missing required section: ## Acceptance Criteria",
                    fix="Add a '## Acceptance Criteria' heading to the feature spec",
                )
            )
    if literature and rel.startswith(("literature/findings/", "goat/literature/findings/")):
        if "Key Numbers & Claims" not in h2_titles:
            findings.append(
                Finding(
                    path=rel,
                    line=None,
                    rule="finding-missing-section",
                    message=(
                        "Finding note is missing required section: ## Key Numbers & Claims"
                    ),
                    fix="Add a '## Key Numbers & Claims' heading to the finding note",
                )
            )


def _brief_group_key(rel: str) -> str:
    """Return the brief group directory key for a file under goat/map/briefs/."""
    parts = PurePosixPath(rel).parts
    if len(parts) == 4:
        return "goat/map/briefs"
    return f"goat/map/briefs/{parts[3]}"


def run_markdown_dag(repo_root: Path, config: BaaConfig) -> GateResult:
    """Validate Markdown links, anchors, 5-layer DAG, cycles, budgets, and doc hygiene."""
    start = time.perf_counter()
    try:
        safe_root = ensure_within_root(repo_root, repo_root)
        repo_files = set(list_repo_files(safe_root))
        md_paths = sorted(
            {
                *(rel for rel in repo_files if rel.lower().endswith(".md")),
                *_walk_goat_markdown(safe_root),
            }
        )

        docs: dict[str, str] = {}
        for rel in md_paths:
            if _is_skipped_path(rel):
                continue
            target = ensure_within_root(safe_root, Path(rel))
            if target.is_file():
                try:
                    docs[rel] = read_text_utf8(target, root=safe_root, allow_bom=True)
                except SafetyError as exc:
                    if isinstance(exc.__cause__, FileNotFoundError) and not os.path.lexists(
                        target
                    ):
                        continue
                    raise

        stripped_by_rel: dict[str, list[str]] = {}
        unclosed_by_rel: dict[str, int | None] = {}
        slug_cache: dict[str, set[str]] = {}
        for rel, text in docs.items():
            non_fenced, unclosed_line = _scan_markdown_lines(text)
            stripped_by_rel[rel] = non_fenced
            unclosed_by_rel[rel] = unclosed_line
            slug_cache[rel] = _extract_heading_slugs(non_fenced)

        findings: list[Finding] = []
        graph: dict[str, list[tuple[str, int]]] = {}
        brief_groups: dict[str, bool] = {}
        dir_cache: dict[Path, tuple[frozenset[str], dict[str, str]]] = {}

        for rel in sorted(docs):
            non_fenced = stripped_by_rel[rel]
            unclosed_line = unclosed_by_rel[rel]
            if unclosed_line is not None:
                findings.append(
                    Finding(
                        path=rel,
                        line=unclosed_line,
                        rule="unclosed-fence",
                        message="Unclosed fenced code block detected",
                        fix="Close the fenced code block with a matching fence marker",
                    )
                )

            if PurePosixPath(rel).name.startswith("_"):
                continue

            caps = config.capabilities
            src_cat = _categorize_path(
                rel,
                specs=caps.specs,
                briefs=caps.briefs,
                literature=caps.literature,
            )
            parent_posix = PurePosixPath(rel).parent.as_posix()
            base_dir = safe_root if parent_posix == "." else safe_root / parent_posix
            edges: list[tuple[str, int]] = []

            for line_no, line in enumerate(non_fenced, start=1):
                scannable = _strip_inline_code(line)
                for match in _MD_LINK_RE.finditer(scannable):
                    raw_target = _clean_link_target(match.group(1))
                    if not raw_target or raw_target.lower().startswith(_EXTERNAL_SCHEMES):
                        continue

                    path_part, _, anchor_part = raw_target.partition("#")
                    decoded_path = unquote(path_part)

                    if decoded_path == "":
                        if not anchor_part:
                            continue
                        target_rel = rel
                        checked_target = safe_root / rel
                        target_exists = True
                    else:
                        if "\x00" in decoded_path:
                            findings.append(
                                Finding(
                                    path=rel,
                                    line=line_no,
                                    rule="broken-link",
                                    message=f"Broken relative link: {raw_target}",
                                    fix="Fix or remove the broken Markdown link",
                                )
                            )
                            continue
                        if decoded_path.startswith("/") and not decoded_path.startswith("//"):
                            candidate = Path(
                                os.path.normpath(
                                    os.path.join(str(safe_root), decoded_path.lstrip("/"))
                                )
                            )
                        else:
                            candidate = Path(
                                os.path.normpath(os.path.join(str(base_dir), decoded_path))
                            )
                        if not _is_lexically_within(safe_root, candidate):
                            findings.append(
                                Finding(
                                    path=rel,
                                    line=line_no,
                                    rule="broken-link",
                                    message=f"Broken relative link: {raw_target}",
                                    fix="Fix or remove the broken Markdown link",
                                )
                            )
                            continue
                        checked_target = ensure_within_root(safe_root, candidate)
                        target_rel = os.path.relpath(
                            str(checked_target), str(safe_root)
                        ).replace("\\", "/")
                        target_exists = checked_target.exists()

                    canonical_rel = (
                        _canonical_on_disk_rel(safe_root, target_rel, dir_cache)
                        if target_exists
                        else None
                    )
                    case_mismatch = canonical_rel is not None and canonical_rel != target_rel
                    dag_target_rel = canonical_rel if canonical_rel is not None else target_rel
                    target_is_dir = target_exists and checked_target.is_dir()
                    if config.dag.enforce:
                        _check_dag_edge(
                            src_rel=rel,
                            src_cat=src_cat,
                            target_rel=dag_target_rel,
                            target_is_dir=target_is_dir,
                            line_no=line_no,
                            raw_target=raw_target,
                            specs=caps.specs,
                            briefs=caps.briefs,
                            literature=caps.literature,
                            findings=findings,
                        )
                        if (
                            target_exists
                            and dag_target_rel != rel
                            and dag_target_rel.lower().endswith(".md")
                        ):
                            edges.append((dag_target_rel, line_no))

                    if not target_exists or case_mismatch:
                        msg = (
                            f"Case-mismatched relative link: {raw_target} "
                            f"(expected {canonical_rel})"
                            if case_mismatch
                            else f"Broken relative link: {raw_target}"
                        )
                        findings.append(
                            Finding(
                                path=rel,
                                line=line_no,
                                rule="broken-link",
                                message=msg,
                                fix="Fix or remove the broken Markdown link",
                            )
                        )
                        continue

                    if (
                        anchor_part
                        and checked_target.is_file()
                        and checked_target.suffix.lower() == ".md"
                    ):
                        if target_rel not in slug_cache:
                            target_text = read_text_utf8(
                                checked_target, root=safe_root, allow_bom=True
                            )
                            slug_cache[target_rel] = _extract_heading_slugs(
                                _scan_markdown_lines(target_text)[0]
                            )
                        anchor_slug = unquote(anchor_part).lower()
                        if anchor_slug not in slug_cache[target_rel]:
                            findings.append(
                                Finding(
                                    path=rel,
                                    line=line_no,
                                    rule="broken-anchor",
                                    message=f"Missing heading anchor: #{anchor_part}",
                                    fix="Update the anchor to match an existing heading",
                                )
                            )

            graph[rel] = edges
            _check_doc_hygiene(
                rel,
                non_fenced,
                specs=caps.specs,
                literature=caps.literature,
                findings=findings,
            )
            if caps.briefs and rel.startswith("goat/map/briefs/"):
                group_key = _brief_group_key(rel)
                has_required = "Hypotheses & Kill Criteria" in _extract_h2_titles(non_fenced)
                brief_groups[group_key] = brief_groups.get(group_key, False) or has_required

        if config.capabilities.briefs:
            for group_key, has_required in sorted(brief_groups.items()):
                if not has_required:
                    findings.append(
                        Finding(
                            path=group_key,
                            line=None,
                            rule="brief-missing-section",
                            message=(
                                "Brief folder is missing required section: "
                                "## Hypotheses & Kill Criteria"
                            ),
                            fix=(
                                "Add a '## Hypotheses & Kill Criteria' heading "
                                "(for example in hypotheses.md) under this brief folder"
                            ),
                        )
                    )

        if config.dag.enforce:
            findings.extend(_detect_cycles(graph))
        _check_core_budgets(safe_root, config, docs, findings)
    except (GitError, SafetyError, ConfigError) as exc:
        return GateResult(
            id=_CHECK_ID,
            status="error",
            duration_ms=elapsed_ms(start),
            findings=(
                Finding(
                    path=None,
                    line=None,
                    rule="markdown-dag-error",
                    message=exc.message,
                    fix=exc.fix,
                ),
            ),
        )

    status = "fail" if findings else "pass"
    return GateResult(_CHECK_ID, status, elapsed_ms(start), tuple(findings))
