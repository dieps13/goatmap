"""Optional core gate auditing GitHub Actions workflows for security defects."""

import codecs
import os
import re
import stat
import time
from dataclasses import dataclass, field
from pathlib import Path

from vibe.core import (
    ConfigError,
    Finding,
    GateResult,
    GitError,
    SafetyError,
    VibeConfig,
    ensure_within_root,
)

_GATE_ID = "ci-security"
_WORKFLOWS_REL = Path(".github/workflows")
_MAX_FILE_BYTES = 2 * 1024 * 1024
_DISALLOWED_BOMS = (
    codecs.BOM_UTF32_LE,
    codecs.BOM_UTF32_BE,
    codecs.BOM_UTF16_LE,
    codecs.BOM_UTF16_BE,
)
_DISALLOWED_REPARSE_TAGS = frozenset({
    0xA0000003,  # IO_REPARSE_TAG_MOUNT_POINT (junction)
    0xA000000C,  # IO_REPARSE_TAG_SYMLINK
    0xA000001D,  # IO_REPARSE_TAG_LX_SYMLINK (WSL symlink)
})
_UNTRUSTED_TRIGGERS = frozenset({"pull_request_target", "workflow_run"})
_SHA40_RE = re.compile(r"^[0-9a-fA-F]{40}$")
_BLOCK_SCALAR_RE = re.compile(r"^[|>][+-]?[1-9]?$|^[|>][1-9]?[+-]?$")
_YAML_ANCHOR_RE = re.compile(r"^&[^\s\[\]{},]+\s*")
_UNTRUSTED_REF_RE = re.compile(
    r"\bgithub\s*\.\s*(?:"
    r"event\s*\.\s*pull_request\s*\.\s*head(?:\s*\.\s*[A-Za-z0-9_]+)?"
    r"|event\s*\[\s*['\"]pull_request['\"]\s*\]\s*\[\s*['\"]head['\"]\s*\]"
    r"|event\s*\.\s*workflow_run\s*\.\s*head_(?:sha|branch)"
    r"|event\s*\[\s*['\"]workflow_run['\"]\s*\]\s*\[\s*['\"]head_(?:sha|branch)['\"]\s*\]"
    r"|event\s*\.\s*workflow_run\s*\.\s*pull_requests\s*\[[^\]]+\]\s*\.\s*head"
    r"(?:\s*\.\s*[A-Za-z0-9_]+)?"
    r"|head_ref"
    r")\b",
    re.IGNORECASE,
)
_SHELL_SEP_RE = re.compile(r"&&|\|\||[;|&`\n]|\$\(")
_SHELL_PREFIX_KW_RE = re.compile(r"^(?:then|do|else|elif|if|[({!])(?=$|\s)")
_VAR_ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=\S*$")


@dataclass
class _StepState:
    uses_value: str | None = None
    uses_line: int | None = None
    with_entries: dict[str, tuple[int, str]] = field(default_factory=dict[str, tuple[int, str]])
    runs: list[tuple[str, list[tuple[int, str]]]] = field(
        default_factory=list[tuple[str, list[tuple[int, str]]]]
    )


@dataclass
class _WorkflowState:
    rel: str
    has_top_permissions: bool = False
    empty_permissions_line: int | None = None
    triggers: set[str] = field(default_factory=set[str])
    findings: list[Finding] = field(default_factory=list[Finding])
    deferred_steps: list[_StepState] = field(default_factory=list[_StepState])


def _elapsed_ms(started: float) -> int:
    return max(0, int((time.perf_counter() - started) * 1000))


def _check_stat_safe(st: os.stat_result, rel: str, *, check_hardlink: bool = False) -> None:
    reparse_tag: object = getattr(st, "st_reparse_tag", 0)
    is_reparse = isinstance(reparse_tag, int) and reparse_tag in _DISALLOWED_REPARSE_TAGS
    if stat.S_ISLNK(st.st_mode) or is_reparse:
        raise SafetyError(
            f"Symlink or junction refused: {rel}",
            fix="Replace symlinks or directory junctions with regular files.",
        )
    if not stat.S_ISREG(st.st_mode):
        raise SafetyError(
            f"Non-regular file refused: {rel}",
            fix="Replace with a regular workflow file.",
        )
    if check_hardlink and st.st_nlink > 1:
        raise SafetyError(
            f"Hardlink refused: {rel}",
            fix="Replace hardlinked workflow files with independent regular files.",
        )


def _read_workflow_text(safe_root: Path, rel: str) -> str:
    target = ensure_within_root(safe_root, Path(rel))
    try:
        lst = os.lstat(target)
    except OSError as exc:
        raise SafetyError(
            f"Cannot inspect workflow metadata for {rel}: {exc}",
            fix="Verify workflow file permissions and remove symlinks.",
        ) from exc
    _check_stat_safe(lst, rel, check_hardlink=True)

    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    try:
        fd = os.open(target, flags)
    except OSError as exc:
        raise SafetyError(
            f"Cannot open workflow file {rel}: {exc}",
            fix="Verify workflow file permissions and remove symlinks.",
        ) from exc

    try:
        st = os.fstat(fd)
        _check_stat_safe(st, rel, check_hardlink=True)
        if (lst.st_dev, lst.st_ino) != (st.st_dev, st.st_ino):
            raise SafetyError(
                f"Workflow file changed while opening: {rel}",
                fix="Re-run the check after concurrent edits complete.",
            )
        if st.st_size > _MAX_FILE_BYTES:
            raise SafetyError(
                f"Workflow file exceeds {_MAX_FILE_BYTES}-byte limit: {rel}",
                fix="Keep workflow files within 2 MB.",
            )

        chunks: list[bytes] = []
        total = 0
        while total <= _MAX_FILE_BYTES:
            chunk = os.read(fd, min(65536, _MAX_FILE_BYTES + 1 - total))
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
    finally:
        os.close(fd)

    if total > _MAX_FILE_BYTES:
        raise SafetyError(
            f"Workflow file exceeds {_MAX_FILE_BYTES}-byte limit: {rel}",
            fix="Keep workflow files within 2 MB.",
        )

    raw = b"".join(chunks)
    if raw.startswith(_DISALLOWED_BOMS):
        raise SafetyError(
            f"Unsupported BOM encoding in workflow file: {rel}",
            fix="Re-save the workflow file as UTF-8.",
        )
    if b"\x00" in raw:
        raise SafetyError(
            f"Binary or NUL-byte content refused in workflow file: {rel}",
            fix="Re-save the workflow file as UTF-8 text.",
        )
    if raw.startswith(codecs.BOM_UTF8):
        raw = raw[len(codecs.BOM_UTF8) :]
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise SafetyError(
            f"Workflow file is not valid UTF-8: {rel}",
            fix="Re-save the workflow file as UTF-8.",
        ) from exc


def _discover_workflows(safe_root: Path) -> list[str]:
    workflows_dir = ensure_within_root(safe_root, _WORKFLOWS_REL)
    if not workflows_dir.exists():
        return []
    if not workflows_dir.is_dir():
        raise SafetyError(
            "Workflow path .github/workflows is not a directory.",
            fix="Replace .github/workflows with a regular directory.",
        )

    rels: list[str] = []
    try:
        entries = sorted(workflows_dir.iterdir(), key=lambda item: item.name)
    except OSError as exc:
        raise SafetyError(
            f"Cannot list .github/workflows: {exc}",
            fix="Verify directory permissions and retry.",
        ) from exc

    for entry in entries:
        lower = entry.name.lower()
        if not (lower.endswith(".yml") or lower.endswith(".yaml")):
            continue
        rel = f".github/workflows/{entry.name}"
        ensure_within_root(safe_root, Path(rel))
        rels.append(rel)
    return rels


def _strip_comment(text: str, *, yaml_mode: bool) -> str:
    """Strip unquoted # comments (YAML requires preceding whitespace or index 0)."""
    quote: str | None = None
    idx = 0
    length = len(text)
    while idx < length:
        ch = text[idx]
        if quote == "'":
            if ch == "'":
                if yaml_mode and idx + 1 < length and text[idx + 1] == "'":
                    idx += 2
                    continue
                quote = None
            idx += 1
            continue
        if quote == '"':
            if ch == "\\" and idx + 1 < length:
                idx += 2
                continue
            if ch == '"':
                quote = None
            idx += 1
            continue
        if ch in {"'", '"'}:
            quote = ch
            idx += 1
            continue
        if ch == "#" and (idx == 0 or text[idx - 1].isspace()):
            return text[:idx].rstrip()
        idx += 1
    return text.rstrip()


def _unquote_scalar(value: str) -> str:
    stripped = value.strip()
    if len(stripped) >= 2 and stripped[0] == "'" and stripped[-1] == "'":
        return stripped[1:-1].replace("''", "'")
    if len(stripped) >= 2 and stripped[0] == '"' and stripped[-1] == '"':
        inner = stripped[1:-1]
        out: list[str] = []
        escapes = {"n": "\n", "r": "\r", "t": "\t", '"': '"', "\\": "\\"}
        idx = 0
        while idx < len(inner):
            ch = inner[idx]
            if ch == "\\" and idx + 1 < len(inner):
                nxt = inner[idx + 1]
                out.append(escapes.get(nxt, nxt))
                idx += 2
                continue
            out.append(ch)
            idx += 1
        return "".join(out)
    return stripped


def _strip_yaml_anchor(raw_val: str) -> str:
    return _YAML_ANCHOR_RE.sub("", raw_val.strip()).strip()


def _has_unclosed_quote(raw_val: str) -> str | None:
    stripped = raw_val.strip()
    if not stripped or stripped[0] not in {"'", '"'}:
        return None
    quote = stripped[0]
    idx = 1
    length = len(stripped)
    while idx < length:
        ch = stripped[idx]
        if quote == "'":
            if ch == "'":
                if idx + 1 < length and stripped[idx + 1] == "'":
                    idx += 2
                    continue
                return None
            idx += 1
            continue
        if ch == "\\" and idx + 1 < length:
            idx += 2
            continue
        if ch == '"':
            return None
        idx += 1
    return quote


def _flow_depth_delta(text: str) -> int:
    quote: str | None = None
    delta = 0
    idx = 0
    length = len(text)
    while idx < length:
        ch = text[idx]
        if quote == "'":
            if ch == "'":
                if idx + 1 < length and text[idx + 1] == "'":
                    idx += 2
                    continue
                quote = None
            idx += 1
            continue
        if quote == '"':
            if ch == "\\" and idx + 1 < length:
                idx += 2
                continue
            if ch == '"':
                quote = None
            idx += 1
            continue
        if ch in {"'", '"'}:
            quote = ch
        elif ch in {"[", "{"}:
            delta += 1
        elif ch in {"]", "}"}:
            delta -= 1
        idx += 1
    return delta


def _split_yaml_mapping(content: str) -> tuple[str, str] | None:
    """Split a comment-stripped YAML mapping line into (unquoted_key, raw_value)."""
    quote: str | None = None
    key_was_quoted = False
    idx = 0
    length = len(content)
    while idx < length:
        ch = content[idx]
        if quote == "'":
            if ch == "'":
                if idx + 1 < length and content[idx + 1] == "'":
                    idx += 2
                    continue
                quote = None
                key_was_quoted = True
            idx += 1
            continue
        if quote == '"':
            if ch == "\\" and idx + 1 < length:
                idx += 2
                continue
            if ch == '"':
                quote = None
                key_was_quoted = True
            idx += 1
            continue
        if ch in {"'", '"'}:
            quote = ch
            idx += 1
            continue
        if ch == ":" and (idx + 1 == length or content[idx + 1].isspace() or key_was_quoted):
            raw_key = content[:idx].strip()
            if not raw_key:
                return None
            return _unquote_scalar(raw_key), content[idx + 1 :].strip()
        if not ch.isspace():
            key_was_quoted = False
        idx += 1
    return None


def _split_flow_items(inner: str) -> list[str]:
    items: list[str] = []
    start = 0
    quote: str | None = None
    depth = 0
    idx = 0
    length = len(inner)
    while idx < length:
        ch = inner[idx]
        if quote == "'":
            if ch == "'":
                if idx + 1 < length and inner[idx + 1] == "'":
                    idx += 2
                    continue
                quote = None
            idx += 1
            continue
        if quote == '"':
            if ch == "\\" and idx + 1 < length:
                idx += 2
                continue
            if ch == '"':
                quote = None
            idx += 1
            continue
        if ch in {"'", '"'}:
            quote = ch
        elif ch in {"[", "{"}:
            depth += 1
        elif ch in {"]", "}"} and depth > 0:
            depth -= 1
        elif ch == "," and depth == 0:
            token = inner[start:idx].strip()
            if token:
                items.append(token)
            start = idx + 1
        idx += 1
    tail = inner[start:].strip()
    if tail:
        items.append(tail)
    return items


def _parse_flow_mapping(value: str) -> dict[str, str]:
    stripped = _strip_yaml_anchor(value)
    if not (stripped.startswith("{") and stripped.endswith("}")):
        return {}
    result: dict[str, str] = {}
    for item in _split_flow_items(stripped[1:-1]):
        pair = _split_yaml_mapping(item)
        if pair is not None:
            result[pair[0]] = pair[1]
    return result


def _parse_inline_on(value: str, triggers: set[str]) -> None:
    stripped = _strip_yaml_anchor(value)
    if not stripped:
        return
    if stripped.startswith("[") and stripped.endswith("]"):
        for item in _split_flow_items(stripped[1:-1]):
            name = _unquote_scalar(item).strip().lower()
            if name:
                triggers.add(name)
        return
    if stripped.startswith("{") and stripped.endswith("}"):
        for key in _parse_flow_mapping(stripped):
            name = key.strip().lower()
            if name:
                triggers.add(name)
        return
    triggers.add(_unquote_scalar(stripped).strip().lower())


def _check_uses_pin(state: _WorkflowState, line_no: int, raw_value: str) -> None:
    uses_value = _unquote_scalar(_strip_yaml_anchor(raw_value))
    if uses_value.startswith("./") or uses_value.startswith("docker://"):
        return
    if "@" not in uses_value:
        state.findings.append(
            Finding(
                path=state.rel,
                line=line_no,
                rule="ci-unpinned-action",
                message="Unpinned action reference; commit SHA is required",
                fix="Pin the uses: reference to a full 40-hex commit SHA.",
            )
        )
        return
    _, git_ref = uses_value.rsplit("@", 1)
    if _SHA40_RE.fullmatch(git_ref) is None:
        state.findings.append(
            Finding(
                path=state.rel,
                line=line_no,
                rule="ci-unpinned-action",
                message="Unpinned action reference; ref must be a 40-hex commit SHA",
                fix="Pin the uses: reference to a full 40-hex commit SHA.",
            )
        )


def _check_permission_entry(
    state: _WorkflowState,
    line_no: int,
    scope: str,
    raw_level: str,
    *,
    is_job: bool = False,
) -> None:
    scope_norm = scope.strip().lower()
    level_norm = _unquote_scalar(_strip_yaml_anchor(raw_level)).strip().lower()
    if level_norm != "write":
        return
    label = "Job-level" if is_job else "Workflow-level"
    if scope_norm == "id-token":
        state.findings.append(
            Finding(
                path=state.rel,
                line=line_no,
                rule="ci-id-token-write",
                message=f"{label} id-token: write permission is forbidden",
                fix="Remove id-token: write from workflow permissions.",
            )
        )
        return
    state.findings.append(
        Finding(
            path=state.rel,
            line=line_no,
            rule="ci-broad-permissions",
            message=f"{label} write permission is too broad",
            fix="Use permissions: read-all, permissions: {}, or explicit read scopes.",
        )
    )


def _handle_permissions(
    state: _WorkflowState,
    line_no: int,
    raw_value: str,
    *,
    is_job: bool,
) -> None:
    if not is_job:
        state.has_top_permissions = True
    stripped = _strip_yaml_anchor(raw_value)
    if not stripped:
        if not is_job:
            state.empty_permissions_line = line_no
        return
    if stripped.startswith("{") and stripped.endswith("}"):
        for scope, level in _parse_flow_mapping(stripped).items():
            _check_permission_entry(state, line_no, scope, level, is_job=is_job)
        return
    level = _unquote_scalar(stripped).strip().lower()
    if level != "read-all":
        label = "Job-level" if is_job else "Workflow-level"
        state.findings.append(
            Finding(
                path=state.rel,
                line=line_no,
                rule="ci-broad-permissions",
                message=f"{label} permissions scalar is too broad or invalid",
                fix="Use permissions: read-all, permissions: {}, or explicit read scopes.",
            )
        )


def _split_shell_commands(line: str) -> list[str]:
    """Split a shell line on unquoted separators while blanking quoted literal content."""
    segments: list[str] = []
    buf: list[str] = []
    quote: str | None = None
    idx = 0
    length = len(line)
    while idx < length:
        ch = line[idx]
        if quote == "'":
            if ch == "'":
                quote = None
            buf.append(" ")
            idx += 1
            continue
        if quote == '"':
            if ch == "\\" and idx + 1 < length:
                buf.append("  ")
                idx += 2
                continue
            if ch == '"':
                quote = None
            buf.append(" ")
            idx += 1
            continue
        if ch in {"'", '"'}:
            quote = ch
            buf.append(" ")
            idx += 1
            continue
        sep_match = _SHELL_SEP_RE.match(line, idx)
        if sep_match is not None:
            segment = "".join(buf).strip()
            if segment:
                segments.append(segment)
            buf.clear()
            idx = sep_match.end()
            continue
        buf.append(ch)
        idx += 1
    tail = "".join(buf).strip()
    if tail:
        segments.append(tail)
    return segments


def _logical_shell_lines(style: str, lines: list[tuple[int, str]]) -> list[tuple[int, str]]:
    """Collapse backslash continuations (and folded block paragraphs for >)."""
    logical: list[tuple[int, str]] = []
    buf_text = ""
    buf_line: int | None = None

    for line_no, raw in lines:
        for sub_line in raw.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
            cleaned = _strip_comment(sub_line, yaml_mode=False).strip()
            if not cleaned:
                if buf_text and buf_line is not None:
                    logical.append((buf_line, buf_text))
                    buf_text = ""
                    buf_line = None
                continue

            has_cont = cleaned.endswith("\\")
            part = cleaned[:-1].rstrip() if has_cont else cleaned
            if buf_line is None:
                buf_line = line_no
                buf_text = part
            else:
                buf_text = f"{buf_text} {part}".strip()

            if has_cont or style == ">":
                continue
            logical.append((buf_line, buf_text))
            buf_text = ""
            buf_line = None

    if buf_text and buf_line is not None:
        logical.append((buf_line, buf_text))
    return logical


_WRAPPER_FLAGS_WITH_ARG = frozenset({"-u", "-g", "-C", "--user", "--group", "--chdir"})
_NPM_FLAGS_WITH_ARG = frozenset({
    "--prefix",
    "-C",
    "--workspace",
    "-w",
    "--registry",
    "--cache",
    "--loglevel",
})


def _is_js_install_command(cmd: str) -> tuple[bool, list[str]]:
    raw = cmd.strip()
    while raw:
        kw_match = _SHELL_PREFIX_KW_RE.match(raw)
        if kw_match is None:
            break
        raw = raw[kw_match.end() :].lstrip()
    tokens = raw.split()
    idx = 0
    while idx < len(tokens):
        tok = tokens[idx]
        if tok.endswith(")") or tok in {"}", ")"}:
            idx += 1
            continue
        if _VAR_ASSIGN_RE.fullmatch(tok) is not None:
            idx += 1
            continue
        if tok in {"env", "sudo", "command", "exec"}:
            idx += 1
            while idx < len(tokens) and tokens[idx].startswith("-"):
                flag = tokens[idx]
                idx += 1
                if flag in _WRAPPER_FLAGS_WITH_ARG and idx < len(tokens):
                    idx += 1
            continue
        break
    if idx >= len(tokens):
        return False, []
    tool = tokens[idx].rsplit("/", 1)[-1].lower()
    idx += 1
    if tool not in {"npm", "pnpm", "yarn", "bun"}:
        return False, []
    while idx < len(tokens) and tokens[idx].startswith("-"):
        flag = tokens[idx]
        idx += 1
        if flag in _NPM_FLAGS_WITH_ARG and "=" not in flag and idx < len(tokens):
            idx += 1
    if idx >= len(tokens):
        return False, []
    sub = tokens[idx].lower()
    is_install = (tool == "npm" and sub in {"install", "i", "ci"}) or (
        tool in {"pnpm", "yarn", "bun"} and sub == "install"
    )
    return is_install, tokens[idx + 1 :]


def _has_effective_ignore_scripts(arg_tokens: list[str]) -> bool:
    enabled = False
    idx = 0
    while idx < len(arg_tokens):
        tok = arg_tokens[idx]
        if tok == "--no-ignore-scripts" or tok == "--ignore-scripts=false":
            enabled = False
        elif tok == "--ignore-scripts=true":
            enabled = True
        elif tok == "--ignore-scripts":
            if idx + 1 < len(arg_tokens) and arg_tokens[idx + 1].lower() == "false":
                enabled = False
                idx += 1
            else:
                enabled = True
        idx += 1
    return enabled


def _check_run_block(
    state: _WorkflowState,
    style: str,
    lines: list[tuple[int, str]],
) -> None:
    for line_no, shell_line in _logical_shell_lines(style, lines):
        for cmd in _split_shell_commands(shell_line):
            is_install, arg_tokens = _is_js_install_command(cmd)
            if is_install and not _has_effective_ignore_scripts(arg_tokens):
                state.findings.append(
                    Finding(
                        path=state.rel,
                        line=line_no,
                        rule="ci-js-ignore-scripts",
                        message="JavaScript install command missing --ignore-scripts",
                        fix="Add --ignore-scripts to npm/pnpm/yarn/bun install commands.",
                    )
                )


def _is_checkout_action(uses_value: str) -> bool:
    repo = uses_value.split("@", 1)[0].strip().lower()
    return repo == "actions/checkout"


def _evaluate_step(state: _WorkflowState, step: _StepState) -> None:
    if step.uses_value is not None and step.uses_line is not None:
        _check_uses_pin(state, step.uses_line, step.uses_value)
        uses_unquoted = _unquote_scalar(_strip_yaml_anchor(step.uses_value))
        if _is_checkout_action(uses_unquoted):
            pc_entry = step.with_entries.get("persist-credentials")
            if pc_entry is None:
                state.findings.append(
                    Finding(
                        path=state.rel,
                        line=step.uses_line,
                        rule="ci-persist-credentials",
                        message="actions/checkout must set with.persist-credentials: false",
                        fix="Add 'persist-credentials: false' under the step's 'with:' block.",
                    )
                )
            elif _strip_yaml_anchor(pc_entry[1]).strip() != "false":
                state.findings.append(
                    Finding(
                        path=state.rel,
                        line=pc_entry[0],
                        rule="ci-persist-credentials",
                        message="actions/checkout must set with.persist-credentials: false",
                        fix="Set 'persist-credentials: false' under the step's 'with:' block.",
                    )
                )

            ref_entry = step.with_entries.get("ref")
            if ref_entry is not None and (state.triggers & _UNTRUSTED_TRIGGERS):
                ref_unquoted = _unquote_scalar(_strip_yaml_anchor(ref_entry[1]))
                if _UNTRUSTED_REF_RE.search(ref_unquoted) is not None:
                    state.findings.append(
                        Finding(
                            path=state.rel,
                            line=ref_entry[0],
                            rule="ci-untrusted-checkout",
                            message=(
                                "Untrusted head ref checkout under pull_request_target "
                                "or workflow_run"
                            ),
                            fix=(
                                "Avoid checking out untrusted PR/workflow_run head refs "
                                "with privileged triggers."
                            ),
                        )
                    )

    for style, run_lines in step.runs:
        _check_run_block(state, style, run_lines)


def _scan_workflow(rel: str, text: str) -> list[Finding]:
    state = _WorkflowState(rel=rel)
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")

    top_section: str | None = None
    on_child_indent: int | None = None
    perms_child_indent: int | None = None
    job_indent: int | None = None
    job_key_indent: int | None = None
    in_job_perms = False
    job_perms_indent: int | None = None
    in_steps = False
    step_list_indent: int | None = None
    step_key_indent: int | None = None
    in_with = False
    with_key_indent: int | None = None
    current_step: _StepState | None = None

    block_parent_indent: int | None = None
    block_style = ""
    block_target: str | None = None
    block_start_line = 0
    block_lines: list[tuple[int, str]] = []

    flow_kind: str | None = None
    flow_line = 0
    flow_buf: list[str] = []
    flow_depth = 0

    quoted_run_quote: str | None = None
    quoted_run_line = 0
    quoted_run_buf: list[str] = []

    def finish_block() -> None:
        nonlocal block_parent_indent, block_style, block_target, block_start_line, block_lines
        if block_parent_indent is None:
            return
        if current_step is not None:
            if block_target == "run":
                current_step.runs.append((block_style, list(block_lines)))
            elif block_target == "ref":
                joined = "\n".join(item for _, item in block_lines)
                current_step.with_entries["ref"] = (block_start_line, joined)
        block_parent_indent = None
        block_style = ""
        block_target = None
        block_start_line = 0
        block_lines = []

    def finish_flow() -> None:
        nonlocal flow_kind, flow_line, flow_buf, flow_depth
        if flow_kind is None:
            return
        combined = " ".join(flow_buf)
        if flow_kind == "on":
            _parse_inline_on(combined, state.triggers)
        elif flow_kind == "permissions-top":
            _handle_permissions(state, flow_line, combined, is_job=False)
        elif flow_kind == "permissions-job":
            _handle_permissions(state, flow_line, combined, is_job=True)
        flow_kind = None
        flow_line = 0
        flow_buf = []
        flow_depth = 0

    def finish_quoted_run() -> None:
        nonlocal quoted_run_quote, quoted_run_line, quoted_run_buf
        if quoted_run_quote is None:
            return
        combined = "\n".join(quoted_run_buf)
        if current_step is not None:
            current_step.runs.append(("", [(quoted_run_line, _unquote_scalar(combined))]))
        quoted_run_quote = None
        quoted_run_line = 0
        quoted_run_buf = []

    def finish_step() -> None:
        nonlocal current_step, step_key_indent, in_with, with_key_indent
        finish_quoted_run()
        if current_step is not None:
            state.deferred_steps.append(current_step)
            current_step = None
        step_key_indent = None
        in_with = False
        with_key_indent = None

    def handle_step_pair(line_no: int, key: str, raw_val: str, key_indent: int) -> None:
        nonlocal in_with, with_key_indent
        nonlocal block_parent_indent, block_style, block_target, block_start_line, block_lines
        nonlocal quoted_run_quote, quoted_run_line, quoted_run_buf
        if current_step is None:
            return
        in_with = False
        with_key_indent = None
        val_clean = _strip_yaml_anchor(raw_val)

        if _BLOCK_SCALAR_RE.fullmatch(val_clean) is not None:
            block_parent_indent = key_indent
            block_style = val_clean[0]
            block_target = "run" if key == "run" else None
            block_start_line = line_no
            block_lines = []
            return

        if key == "uses":
            current_step.uses_value = val_clean
            current_step.uses_line = line_no
        elif key == "with":
            if val_clean.startswith("{") and val_clean.endswith("}"):
                for w_key, w_val in _parse_flow_mapping(val_clean).items():
                    current_step.with_entries[w_key.strip().lower()] = (line_no, w_val)
            elif not val_clean:
                in_with = True
                with_key_indent = None
        elif key == "run" and val_clean:
            open_q = _has_unclosed_quote(val_clean)
            if open_q is not None:
                quoted_run_quote = open_q
                quoted_run_line = line_no
                quoted_run_buf = [val_clean]
            else:
                current_step.runs.append(("", [(line_no, _unquote_scalar(val_clean))]))

    for line_no, raw_line in enumerate(normalized.split("\n"), 1):
        if quoted_run_quote is not None:
            quoted_run_buf.append(raw_line)
            if _has_unclosed_quote("\n".join(quoted_run_buf)) is None:
                finish_quoted_run()
            continue

        stripped_indent = raw_line.lstrip(" ")
        indent = len(raw_line) - len(stripped_indent)

        if block_parent_indent is not None:
            if not stripped_indent.strip() or indent > block_parent_indent:
                if block_target is not None:
                    block_lines.append((line_no, raw_line[min(indent, len(raw_line)) :]))
                continue
            finish_block()

        if flow_kind is not None:
            cleaned_flow = _strip_comment(stripped_indent, yaml_mode=True)
            if cleaned_flow:
                flow_buf.append(cleaned_flow)
                flow_depth += _flow_depth_delta(cleaned_flow)
                if flow_depth <= 0:
                    finish_flow()
            continue

        if not stripped_indent.strip() or stripped_indent.startswith("#"):
            continue
        if indent == 0 and stripped_indent.strip() in {"---", "..."}:
            continue

        cleaned = _strip_comment(stripped_indent, yaml_mode=True)
        if not cleaned:
            continue

        if top_section == "on" and (cleaned == "-" or cleaned.startswith("- ")):
            item = cleaned[2:].strip() if cleaned.startswith("- ") else ""
            if item:
                state.triggers.add(_unquote_scalar(_strip_yaml_anchor(item)).strip().lower())
            continue

        if (
            top_section == "jobs"
            and in_steps
            and job_key_indent is not None
            and indent >= job_key_indent
            and (cleaned == "-" or cleaned.startswith("- "))
            and (step_list_indent is None or indent == step_list_indent)
        ):
            finish_step()
            step_list_indent = indent
            current_step = _StepState()
            if cleaned.startswith("- "):
                after_dash = cleaned[2:]
                extra_ws = len(after_dash) - len(after_dash.lstrip(" "))
                body = after_dash.lstrip(" ")
                step_key_indent = indent + 2 + extra_ws
                pair = _split_yaml_mapping(body)
                if pair is not None:
                    handle_step_pair(line_no, pair[0], pair[1], step_key_indent)
            continue

        if indent == 0:
            finish_step()
            in_steps = False
            in_job_perms = False
            job_perms_indent = None
            step_list_indent = None
            job_indent = None
            job_key_indent = None
            on_child_indent = None
            perms_child_indent = None
            top_section = None
            pair = _split_yaml_mapping(cleaned)
            if pair is None:
                continue
            key, raw_val = pair
            val_clean = _strip_yaml_anchor(raw_val)
            if _BLOCK_SCALAR_RE.fullmatch(val_clean) is not None:
                block_parent_indent = 0
                block_style = val_clean[0]
                block_target = None
                block_lines = []
                continue
            top_section = key
            if key == "on":
                if val_clean.startswith(("[", "{")) and _flow_depth_delta(val_clean) > 0:
                    flow_kind = "on"
                    flow_line = line_no
                    flow_buf = [val_clean]
                    flow_depth = _flow_depth_delta(val_clean)
                else:
                    _parse_inline_on(val_clean, state.triggers)
            elif key == "permissions":
                if val_clean.startswith("{") and _flow_depth_delta(val_clean) > 0:
                    state.has_top_permissions = True
                    flow_kind = "permissions-top"
                    flow_line = line_no
                    flow_buf = [val_clean]
                    flow_depth = _flow_depth_delta(val_clean)
                else:
                    _handle_permissions(state, line_no, val_clean, is_job=False)
            continue

        if top_section == "on":
            if on_child_indent is None:
                on_child_indent = indent
            if indent == on_child_indent:
                if cleaned.startswith("- "):
                    name = _unquote_scalar(_strip_yaml_anchor(cleaned[2:].strip())).strip().lower()
                    if name:
                        state.triggers.add(name)
                else:
                    pair = _split_yaml_mapping(cleaned)
                    if pair is not None:
                        state.triggers.add(pair[0].strip().lower())
            continue

        if top_section == "permissions":
            if perms_child_indent is None:
                perms_child_indent = indent
            if indent == perms_child_indent:
                pair = _split_yaml_mapping(cleaned)
                if pair is not None:
                    state.empty_permissions_line = None
                    _check_permission_entry(state, line_no, pair[0], pair[1], is_job=False)
            continue

        if top_section != "jobs":
            continue

        if job_indent is None:
            job_indent = indent

        if indent == job_indent:
            finish_step()
            in_steps = False
            in_job_perms = False
            job_perms_indent = None
            step_list_indent = None
            job_key_indent = None
            continue

        if indent < job_indent:
            continue

        if job_key_indent is None:
            job_key_indent = indent

        if in_job_perms and indent > job_key_indent:
            if job_perms_indent is None:
                job_perms_indent = indent
            if indent == job_perms_indent:
                pair = _split_yaml_mapping(cleaned)
                if pair is not None:
                    _check_permission_entry(state, line_no, pair[0], pair[1], is_job=True)
            continue

        if in_steps and indent > (step_list_indent if step_list_indent is not None else indent):
            if current_step is None:
                continue
            if step_key_indent is None:
                step_key_indent = indent
            if in_with and indent > step_key_indent:
                if with_key_indent is None:
                    with_key_indent = indent
                if indent == with_key_indent:
                    pair = _split_yaml_mapping(cleaned)
                    if pair is not None:
                        w_key, w_val = pair
                        w_key_norm = w_key.strip().lower()
                        w_val_clean = _strip_yaml_anchor(w_val)
                        if _BLOCK_SCALAR_RE.fullmatch(w_val_clean) is not None:
                            block_parent_indent = indent
                            block_style = w_val_clean[0]
                            block_target = "ref" if w_key_norm == "ref" else None
                            block_start_line = line_no
                            block_lines = []
                        else:
                            current_step.with_entries[w_key_norm] = (line_no, w_val_clean)
                continue
            if indent == step_key_indent:
                pair = _split_yaml_mapping(cleaned)
                if pair is not None:
                    handle_step_pair(line_no, pair[0], pair[1], indent)
                continue
            continue

        if indent == job_key_indent:
            finish_step()
            in_steps = False
            in_job_perms = False
            job_perms_indent = None
            step_list_indent = None
            pair = _split_yaml_mapping(cleaned)
            if pair is None:
                continue
            key, raw_val = pair
            val_clean = _strip_yaml_anchor(raw_val)
            if _BLOCK_SCALAR_RE.fullmatch(val_clean) is not None:
                block_parent_indent = indent
                block_style = val_clean[0]
                block_target = None
                block_lines = []
            elif key == "uses":
                _check_uses_pin(state, line_no, val_clean)
            elif key == "permissions":
                if not val_clean:
                    in_job_perms = True
                elif val_clean.startswith("{") and _flow_depth_delta(val_clean) > 0:
                    flow_kind = "permissions-job"
                    flow_line = line_no
                    flow_buf = [val_clean]
                    flow_depth = _flow_depth_delta(val_clean)
                else:
                    _handle_permissions(state, line_no, val_clean, is_job=True)
            elif key == "steps" and not val_clean:
                in_steps = True

    finish_quoted_run()
    finish_block()
    finish_flow()
    finish_step()

    if not state.has_top_permissions:
        state.findings.append(
            Finding(
                path=state.rel,
                line=1,
                rule="ci-broad-permissions",
                message="Missing top-level permissions block in workflow",
                fix="Add top-level 'permissions: read-all' or explicit least-privilege scopes.",
            )
        )
    elif state.empty_permissions_line is not None:
        state.findings.append(
            Finding(
                path=state.rel,
                line=state.empty_permissions_line,
                rule="ci-broad-permissions",
                message="Top-level permissions block is empty",
                fix="Use 'permissions: {}', 'permissions: read-all', or explicit read scopes.",
            )
        )

    for step in state.deferred_steps:
        _evaluate_step(state, step)

    return state.findings


def run_ci_security(repo_root: Path, config: VibeConfig) -> GateResult:
    """Audit .github/workflows/*.{yml,yaml} using pure stdlib security checks."""
    started = time.perf_counter()
    _ = config
    try:
        safe_root = ensure_within_root(repo_root, repo_root)
        workflow_rels = _discover_workflows(safe_root)
        if not workflow_rels:
            return GateResult(_GATE_ID, "skip", _elapsed_ms(started), ())

        findings: list[Finding] = []
        for rel in workflow_rels:
            text = _read_workflow_text(safe_root, rel)
            findings.extend(_scan_workflow(rel, text))
    except (GitError, SafetyError, ConfigError) as exc:
        return GateResult(
            _GATE_ID,
            "error",
            _elapsed_ms(started),
            (
                Finding(
                    path=None,
                    line=None,
                    rule="ci-security-error",
                    message=exc.message,
                    fix=exc.fix,
                ),
            ),
        )

    findings.sort(key=lambda item: (item.path or "", item.line or 0, item.rule, item.message))
    status = "fail" if findings else "pass"
    return GateResult(_GATE_ID, status, _elapsed_ms(started), tuple(findings))
