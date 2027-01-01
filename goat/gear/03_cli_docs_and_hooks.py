"""Self-hosted custom check for CLI-in-docs drift and pre-commit git exec bit."""

import argparse
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOC_FILES = (
    "README.md",
    "AGENTS.md",
    "goat/LAWS.md",
    "goat/TRAIL.md",
    "goat/LEGEND.md",
    "goat/map/specs/features/core/cli-contract.md",
    "skills/goat-trail/SKILL.md",
    "skills/goat-trail/references/commands.md",
    "src/baa/assets/templates/AGENTS.md.tmpl",
)


def _iter_doc_files(root: Path) -> list[str]:
    files: list[str] = list(DOC_FILES)
    seen = set(files)
    specs_dir = root / "goat" / "map" / "specs" / "features" / "core"
    if specs_dir.is_dir():
        for spec_path in sorted(specs_dir.glob("*.md"), key=lambda p: p.name):
            if spec_path.name.startswith("_"):
                continue
            rel = spec_path.relative_to(root).as_posix()
            if rel not in seen:
                files.append(rel)
                seen.add(rel)
    return files
HOOK_PATH = ".githooks/pre-commit"

_FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
_INLINE_CODE_RE = re.compile(r"`([^`\n]+)`")
_CHAIN_SPLIT_RE = re.compile(r"&&|\|\||[|;>]")
_BAA_INVOCATION_RE = re.compile(r"(?:^|\s|[/\\])baa(?:\.py|\.exe)?\s+([^\n]+)")
_SHELL_INTERP_WORDS = frozenset({"command", "cli", "harness", "is", "not", "or", "baa"})


def _load_cli_surface(
    root: Path,
) -> tuple[
    set[str],
    dict[str, set[str]],
    set[str],
    dict[str, set[str]],
    dict[str, dict[str, set[str]]],
    dict[str, dict[str, set[str]]],
]:
    src_dir = str(root / "src")
    added = src_dir not in sys.path
    if added:
        sys.path.insert(0, src_dir)
    try:
        from baa.cli import build_parser

        parser = build_parser()
    finally:
        if added and src_dir in sys.path:
            sys.path.remove(src_dir)

    root_flags: set[str] = set()
    root_value_flags: set[str] = set()
    for action in parser._actions:
        root_flags.update(action.option_strings)
        if action.nargs != 0 and not isinstance(action, argparse._SubParsersAction):
            root_value_flags.update(action.option_strings)

    subcommands: dict[str, set[str]] = {}
    subcommand_value_flags: dict[str, set[str]] = {}
    nested_subcommands: dict[str, dict[str, set[str]]] = {}
    nested_value_flags: dict[str, dict[str, set[str]]] = {}
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            for cmd_name, subparser in action.choices.items():
                flags = set(root_flags)
                cmd_value_flags = set(root_value_flags)
                nested_actions: list[argparse._SubParsersAction] = []
                for sub_action in subparser._actions:
                    flags.update(sub_action.option_strings)
                    if (
                        sub_action.nargs != 0
                        and not isinstance(sub_action, argparse._SubParsersAction)
                    ):
                        cmd_value_flags.update(sub_action.option_strings)
                    if isinstance(sub_action, argparse._SubParsersAction):
                        nested_actions.append(sub_action)
                nested_map: dict[str, set[str]] = {}
                nested_val_map: dict[str, set[str]] = {}
                for nested_action_group in nested_actions:
                    for nested_name, nested_parser in nested_action_group.choices.items():
                        nested_flags = set(flags)
                        n_val_flags = set(cmd_value_flags)
                        for nested_action in nested_parser._actions:
                            nested_flags.update(nested_action.option_strings)
                            if (
                                nested_action.nargs != 0
                                and not isinstance(nested_action, argparse._SubParsersAction)
                            ):
                                n_val_flags.update(nested_action.option_strings)
                        nested_map[nested_name] = nested_flags
                        nested_val_map[nested_name] = n_val_flags
                subcommands[cmd_name] = flags
                subcommand_value_flags[cmd_name] = cmd_value_flags
                if nested_map:
                    nested_subcommands[cmd_name] = nested_map
                    nested_value_flags[cmd_name] = nested_val_map
    return (
        root_flags,
        subcommands,
        root_value_flags,
        subcommand_value_flags,
        nested_subcommands,
        nested_value_flags,
    )


def _extract_code_snippets(text: str, *, is_shell_template: bool) -> list[tuple[int, str]]:
    if is_shell_template:
        return [
            (line_no, line)
            for line_no, line in enumerate(text.splitlines(), start=1)
            if line.strip() and not line.lstrip().startswith("#")
        ]

    snippets: list[tuple[int, str]] = []
    fence_char: str | None = None
    fence_len = 0
    out_of_scope_level: int | None = None
    for line_no, line in enumerate(text.splitlines(), start=1):
        if fence_char is not None:
            stripped = line.lstrip(" ")
            run_len = len(stripped) - len(stripped.lstrip(fence_char))
            if run_len >= fence_len and stripped[run_len:].strip() == "":
                fence_char = None
                fence_len = 0
                continue
            if out_of_scope_level is None and line.strip() and not line.lstrip().startswith("#"):
                snippets.append((line_no, line))
            continue

        heading_match = re.match(r"^(#{1,6})\s+(.+?)\s*$", line)
        if heading_match is not None:
            level = len(heading_match.group(1))
            title = heading_match.group(2).strip().lower()
            if out_of_scope_level is not None and level <= out_of_scope_level:
                out_of_scope_level = None
            if title == "out of scope":
                out_of_scope_level = level
                continue

        match = _FENCE_RE.match(line)
        if match is not None:
            marker = match.group(1)
            rest = line[match.end() :]
            if marker[0] != "`" or "`" not in rest:
                fence_char = marker[0]
                fence_len = len(marker)
                continue
        if out_of_scope_level is None:
            for inline in _INLINE_CODE_RE.finditer(line):
                snippets.append((line_no, inline.group(1)))
    return snippets


def _is_baa_prose_segment(segment: str) -> bool:
    stripped = segment.strip()
    if stripped.startswith(("echo ", "print(")):
        return True
    return "command -v baa" in stripped


def _clean_token(token: str) -> str:
    return token.strip("[](),\"':")


def _split_leading_root_flags(
    tokens: list[str],
    value_flags: set[str],
) -> tuple[list[str], str | None, list[str]]:
    leading: list[str] = []
    idx = 0
    while idx < len(tokens):
        cleaned = _clean_token(tokens[idx])
        if cleaned == "--":
            return leading, None, []
        if not cleaned.startswith("-"):
            return leading, cleaned, tokens[idx + 1 :]
        flag_name = cleaned.split("=", 1)[0]
        leading.append(tokens[idx])
        idx += 1
        if flag_name in value_flags and "=" not in cleaned and idx < len(tokens):
            idx += 1
    return leading, None, []


def _tokenize_invocation(raw_args: str) -> list[str]:
    stripped = raw_args.strip()
    if not stripped:
        return []
    try:
        return shlex.split(stripped, posix=True)
    except ValueError:
        return stripped.split()


def check_docs_cli_drift(root: Path) -> list[str]:
    """Validate that documented baa CLI subcommands and flags exist in argparse."""
    (
        root_flags,
        subcommands,
        root_value_flags,
        subcommand_value_flags,
        nested_subcommands,
        nested_value_flags,
    ) = _load_cli_surface(root)
    errors: list[str] = []

    for rel in _iter_doc_files(root):
        path = root / rel
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        is_hook_tmpl = rel.endswith(".tmpl") and "hook" in rel
        snippets = _extract_code_snippets(text, is_shell_template=is_hook_tmpl)
        for line_no, snippet in snippets:
            for segment in _CHAIN_SPLIT_RE.split(snippet):
                seg = segment.strip()
                if not seg or _is_baa_prose_segment(seg):
                    continue
                seg = seg.removeprefix("exec ").strip()
                for match in _BAA_INVOCATION_RE.finditer(seg):
                    raw_tokens = _tokenize_invocation(match.group(1))
                    if not raw_tokens:
                        continue
                    leading_flags, cmd_token, rest_tokens = _split_leading_root_flags(
                        raw_tokens,
                        root_value_flags,
                    )
                    if cmd_token is None or cmd_token.startswith("<"):
                        scope = "baa"
                        flag_tokens = leading_flags
                        allowed = root_flags
                        active_value_flags = root_value_flags
                    elif cmd_token in subcommands:
                        scope = f"baa {cmd_token}"
                        allowed = subcommands[cmd_token]
                        active_value_flags = subcommand_value_flags[cmd_token]
                        flag_tokens = [*leading_flags, *rest_tokens]
                        if cmd_token in nested_subcommands:
                            nested_leading, nested_token, nested_rest = _split_leading_root_flags(
                                rest_tokens,
                                subcommand_value_flags[cmd_token],
                            )
                            unknown_parent_flag = False
                            for raw_tok in nested_leading:
                                cleaned_lead = _clean_token(raw_tok)
                                if not cleaned_lead.startswith("-") or cleaned_lead in ("-", "--"):
                                    continue
                                lead_flag = cleaned_lead.split("=", 1)[0]
                                if lead_flag not in allowed:
                                    errors.append(
                                        f"{rel}:{line_no}: unknown flag '{lead_flag}' for {scope}"
                                    )
                                    unknown_parent_flag = True
                            if unknown_parent_flag:
                                continue
                            flag_tokens = [*leading_flags, *nested_rest]
                            if nested_token is None or nested_token.startswith(("<", "{")):
                                pass
                            elif nested_token in nested_subcommands[cmd_token]:
                                scope = f"baa {cmd_token} {nested_token}"
                                allowed = nested_subcommands[cmd_token][nested_token]
                                active_value_flags = nested_value_flags[cmd_token][nested_token]
                            elif nested_token in _SHELL_INTERP_WORDS:
                                continue
                            else:
                                errors.append(
                                    f"{rel}:{line_no}: unknown baa {cmd_token} subcommand "
                                    f"'{nested_token}'"
                                )
                                continue
                    elif cmd_token in _SHELL_INTERP_WORDS:
                        continue
                    else:
                        errors.append(f"{rel}:{line_no}: unknown baa subcommand '{cmd_token}'")
                        continue

                    idx = 0
                    while idx < len(flag_tokens):
                        cleaned = _clean_token(flag_tokens[idx])
                        idx += 1
                        if cleaned == "--":
                            break
                        if not cleaned.startswith("-") or cleaned == "-":
                            continue
                        flag_name = cleaned.split("=", 1)[0]
                        if flag_name.startswith("<") or flag_name in ("--...", "-..."):
                            continue
                        if flag_name not in allowed:
                            errors.append(
                                f"{rel}:{line_no}: unknown flag '{flag_name}' for {scope}"
                            )
                        elif flag_name in active_value_flags and "=" not in cleaned:
                            idx += 1
    return errors


def check_pre_commit_exec_mode(root: Path) -> list[str]:
    """Ensure tracked .githooks/pre-commit has git index mode 100755."""
    try:
        env = {
            **os.environ,
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_OPTIONAL_LOCKS": "0",
        }
        proc = subprocess.run(
            ["git", "ls-files", "--stage", "--", HOOK_PATH],
            cwd=root,
            env=env,
            shell=False,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10.0,
            check=False,
        )
    except OSError as exc:
        return [f"Failed to run git ls-files for {HOOK_PATH}: {exc}"]
    if proc.returncode != 0:
        detail = proc.stderr.strip() or f"exit code {proc.returncode}"
        return [f"git ls-files failed for {HOOK_PATH}: {detail}"]
    output = proc.stdout.strip()
    if not output:
        return []
    mode = output.split()[0]
    if mode != "100755":
        return [
            f"{HOOK_PATH} has git mode {mode} (expected 100755); "
            f"run 'git update-index --chmod=+x {HOOK_PATH}'"
        ]
    return []


def main() -> int:
    errors = [*check_docs_cli_drift(ROOT), *check_pre_commit_exec_mode(ROOT)]
    if errors:
        for line in errors:
            print(line, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
