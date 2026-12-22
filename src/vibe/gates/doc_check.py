"""Markdown link, anchor, router budget, spec/ADR section, and RFC hygiene gate."""

from __future__ import annotations

import os
import re
import time
from pathlib import Path, PurePosixPath
from urllib.parse import unquote

from vibe.core import (
    ConfigError,
    Finding,
    GateResult,
    GitError,
    SafetyError,
    VibeConfig,
    ensure_within_root,
    list_repo_files,
    read_text_utf8,
)

_GATE_ID = "doc-check"
_EXTERNAL_SCHEMES = ("http://", "https://", "mailto:", "tel:", "data:")
_NORMATIVE_ROOT_FILES = frozenset({"AGENTS.md", "RULES.md", "README.md"})
_REQUIRED_SPEC_SECTIONS = ("Scope", "Acceptance Criteria")
_REQUIRED_ADR_SECTIONS = ("Decision",)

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


def _elapsed_ms(start: float) -> int:
    return int((time.monotonic() - start) * 1000)


def _normalize_dir(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = value.replace("\\", "/").strip("/")
    return normalized or None


def _expand_leading_tabs(line: str) -> tuple[int, int]:
    """Return (visual_indent_col, raw_prefix_len) expanding leading tabs to 4-space stops."""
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


def _strip_comments_on_line(line: str, in_comment: bool) -> tuple[str, bool]:
    """Replace HTML comment spans on one non-fenced line with spaces; respect inline code."""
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
    """Strip fenced code blocks and HTML comments in one pass; report unclosed fence line."""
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


def _strip_fenced_code(text: str) -> list[str]:
    """Replace fenced code blocks and HTML comments with blank/space text preserving lines."""
    lines, _ = _scan_markdown_lines(text)
    return lines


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


def _strip_inline_code(line: str) -> str:
    """Replace inline code spans with spaces of equal length."""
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


def _is_normative_doc(
    rel: str,
    decisions_dir: str | None,
    specs_dir: str | None,
) -> bool:
    if rel in _NORMATIVE_ROOT_FILES:
        return True
    if decisions_dir is not None and rel.startswith(f"{decisions_dir}/"):
        return True
    return specs_dir is not None and rel.startswith(f"{specs_dir}/")


def _file_byte_size(path: Path) -> int:
    try:
        return path.stat().st_size
    except OSError as exc:
        raise SafetyError(
            f"Cannot inspect file size for {path}: {exc}",
            fix="Verify the file exists and is readable.",
        ) from exc


def _load_markdown_docs(safe_root: Path, repo_files: list[str]) -> dict[str, str]:
    docs: dict[str, str] = {}
    for rel in repo_files:
        if not rel.lower().endswith(".md"):
            continue
        target = ensure_within_root(safe_root, Path(rel))
        if not target.is_file():
            continue
        docs[rel] = read_text_utf8(target, root=safe_root, allow_bom=True)
    return docs


def _check_links_and_anchors(
    *,
    safe_root: Path,
    rel: str,
    non_fenced_lines: list[str],
    slug_cache: dict[str, set[str]],
    decisions_dir: str | None,
    specs_dir: str | None,
    open_rfc_dir: str | None,
    findings: list[Finding],
) -> None:
    parent_posix = PurePosixPath(rel).parent.as_posix()
    base_dir = safe_root if parent_posix == "." else safe_root / parent_posix
    normative = open_rfc_dir is not None and _is_normative_doc(rel, decisions_dir, specs_dir)
    open_rfc_lower = open_rfc_dir.lower() if open_rfc_dir is not None else ""

    for line_no, line in enumerate(non_fenced_lines, start=1):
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
                candidate = Path(os.path.normpath(os.path.join(str(base_dir), decoded_path)))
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
                target_rel = os.path.relpath(str(checked_target), str(safe_root)).replace(
                    "\\", "/"
                )
                target_exists = checked_target.exists()

            if normative and open_rfc_lower:
                target_lower = target_rel.lower()
                if target_lower == open_rfc_lower or target_lower.startswith(
                    f"{open_rfc_lower}/"
                ):
                    findings.append(
                        Finding(
                            path=rel,
                            line=line_no,
                            rule="normative-rfc-link",
                            message=(
                                "Normative doc links into non-normative RFC folder: "
                                f"{raw_target}"
                            ),
                            fix=(
                                "Remove the link or wait until the RFC is promoted or rejected"
                            ),
                        )
                    )

            if not target_exists:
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

            if not anchor_part or not checked_target.is_file():
                continue
            if checked_target.suffix.lower() != ".md":
                continue

            if target_rel not in slug_cache:
                target_text = read_text_utf8(checked_target, root=safe_root, allow_bom=True)
                slug_cache[target_rel] = _extract_heading_slugs(_strip_fenced_code(target_text))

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


def _check_router_budgets(
    *,
    safe_root: Path,
    config: VibeConfig,
    docs: dict[str, str],
    findings: list[Finding],
) -> None:
    max_lines = config.repo.router_max_lines
    max_bytes = config.repo.router_max_bytes
    for router_rel in config.paths.routers:
        router_path = ensure_within_root(safe_root, Path(router_rel))
        if not router_path.exists() or not router_path.is_file():
            continue
        text = (
            docs[router_rel]
            if router_rel in docs
            else read_text_utf8(router_path, root=safe_root, allow_bom=True)
        )
        line_count = len(text.splitlines())
        if line_count > max_lines:
            findings.append(
                Finding(
                    path=router_rel,
                    line=None,
                    rule="router-max-lines",
                    message=f"Router file exceeds line budget ({line_count} > {max_lines})",
                    fix="Trim router file and move details to on-demand docs",
                )
            )
        byte_count = _file_byte_size(router_path)
        if byte_count > max_bytes:
            findings.append(
                Finding(
                    path=router_rel,
                    line=None,
                    rule="router-max-bytes",
                    message=f"Router file exceeds byte budget ({byte_count} > {max_bytes})",
                    fix="Trim router file and move details to on-demand docs",
                )
            )


def _dir_present(safe_root: Path, rel_dir: str | None) -> bool:
    if rel_dir is None:
        return False
    dir_path = ensure_within_root(safe_root, Path(rel_dir))
    return dir_path.is_dir()


def _check_spec_and_adr_sections(
    *,
    rel: str,
    non_fenced_lines: list[str],
    specs_dir: str | None,
    decisions_dir: str | None,
    findings: list[Finding],
) -> None:
    basename = PurePosixPath(rel).name
    if basename.startswith("_"):
        return

    if specs_dir is not None and rel.startswith(f"{specs_dir}/"):
        titles = _extract_h2_titles(non_fenced_lines)
        for section in _REQUIRED_SPEC_SECTIONS:
            if section not in titles:
                findings.append(
                    Finding(
                        path=rel,
                        line=None,
                        rule="spec-missing-section",
                        message=f"Spec file is missing required section: ## {section}",
                        fix=f"Add a '## {section}' heading to the spec file",
                    )
                )

    if decisions_dir is not None and rel.startswith(f"{decisions_dir}/"):
        remainder = rel[len(decisions_dir) + 1 :]
        if "/" in remainder:
            return
        titles = _extract_h2_titles(non_fenced_lines)
        for section in _REQUIRED_ADR_SECTIONS:
            if section not in titles:
                findings.append(
                    Finding(
                        path=rel,
                        line=None,
                        rule="adr-missing-section",
                        message=f"ADR file is missing required section: ## {section}",
                        fix=f"Add a '## {section}' heading to the ADR file",
                    )
                )


def _check_rfc_status_lines(
    *,
    rel: str,
    non_fenced_lines: list[str],
    rfcs_dir: str,
    findings: list[Finding],
) -> None:
    if not rel.startswith(f"{rfcs_dir}/"):
        return
    basename = PurePosixPath(rel).name
    if basename.lower() == "readme.md" or basename.startswith("_"):
        return
    for line_no, line in enumerate(non_fenced_lines, start=1):
        if _RFC_STATUS_RE.match(line) is not None:
            findings.append(
                Finding(
                    path=rel,
                    line=line_no,
                    rule="rfc-status-line",
                    message="RFC file must not contain a Status metadata line",
                    fix="Remove the '- **Status:**' line; the RFC folder tracks status",
                )
            )


def run_doc_check(repo_root: Path, config: VibeConfig) -> GateResult:
    """Validate repository Markdown links, anchors, router budgets, and doc conventions."""
    start = time.monotonic()
    try:
        safe_root = ensure_within_root(repo_root, repo_root)
        repo_files = list_repo_files(safe_root)
        docs = _load_markdown_docs(safe_root, repo_files)

        raw_specs_dir = _normalize_dir(config.paths.specs_dir)
        raw_decisions_dir = _normalize_dir(config.paths.decisions_dir)
        raw_rfcs_dir = _normalize_dir(config.paths.rfcs_dir)

        specs_dir = raw_specs_dir if _dir_present(safe_root, raw_specs_dir) else None
        decisions_dir = (
            raw_decisions_dir if _dir_present(safe_root, raw_decisions_dir) else None
        )
        rfcs_dir = raw_rfcs_dir if _dir_present(safe_root, raw_rfcs_dir) else None
        open_rfc_dir = f"{rfcs_dir}/open" if rfcs_dir is not None else None

        stripped_by_rel: dict[str, list[str]] = {}
        unclosed_by_rel: dict[str, int | None] = {}
        slug_cache: dict[str, set[str]] = {}
        for rel, text in docs.items():
            non_fenced, unclosed_line = _scan_markdown_lines(text)
            stripped_by_rel[rel] = non_fenced
            unclosed_by_rel[rel] = unclosed_line
            slug_cache[rel] = _extract_heading_slugs(non_fenced)

        findings: list[Finding] = []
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
            _check_links_and_anchors(
                safe_root=safe_root,
                rel=rel,
                non_fenced_lines=non_fenced,
                slug_cache=slug_cache,
                decisions_dir=decisions_dir,
                specs_dir=specs_dir,
                open_rfc_dir=open_rfc_dir,
                findings=findings,
            )
            _check_spec_and_adr_sections(
                rel=rel,
                non_fenced_lines=non_fenced,
                specs_dir=specs_dir,
                decisions_dir=decisions_dir,
                findings=findings,
            )
            if rfcs_dir is not None:
                _check_rfc_status_lines(
                    rel=rel,
                    non_fenced_lines=non_fenced,
                    rfcs_dir=rfcs_dir,
                    findings=findings,
                )

        _check_router_budgets(
            safe_root=safe_root,
            config=config,
            docs=docs,
            findings=findings,
        )
    except (GitError, SafetyError, ConfigError) as exc:
        return GateResult(
            id=_GATE_ID,
            status="error",
            duration_ms=_elapsed_ms(start),
            findings=(
                Finding(
                    path=None,
                    line=None,
                    rule="doc-check-error",
                    message=exc.message,
                    fix=exc.fix,
                ),
            ),
        )

    status = "fail" if findings else "pass"
    return GateResult(
        id=_GATE_ID,
        status=status,
        duration_ms=_elapsed_ms(start),
        findings=tuple(findings),
    )
