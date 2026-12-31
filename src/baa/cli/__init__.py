"""CLI entry point for Show Me The Goat v2 (3 commands: init, status, check)."""

import argparse
import sys
import traceback
from pathlib import Path
from typing import NoReturn, cast

from baa.cli.check_cmd import run_check
from baa.cli.formatters import (
    configure_stdio,
    format_check_text,
    format_error_text,
    format_json_report,
    format_status_json,
    format_status_text,
)
from baa.cli.init_cmd import run_init
from baa.cli.status_cmd import run_status
from baa.core import (
    CLI_NAME,
    BaaError,
    ConfigError,
    ControlMode,
    ExitCode,
    Finding,
    GateResult,
    ReviewerKind,
    __version__,
)

__all__ = ["build_parser", "main"]

_VALUE_FLAGS = frozenset(
    {
        "-C",
        "--directory",
        "--only",
        "--with",
        "--mode",
        "--reviewer",
        "--protect-after-tag",
        "--record",
        "--actor",
        "--base",
    }
)
_VALID_CAPABILITY_ORDER = ("specs", "briefs", "literature")


class _CliUsageError(BaaError):
    """Raised when argparse encounters invalid flags or arguments."""

    def __init__(self, message: str) -> None:
        super().__init__(
            message,
            fix=f"Run '{CLI_NAME} --help' for valid flags and commands.",
            exit_code=ExitCode.ERROR,
        )


class _BaaArgumentParser(argparse.ArgumentParser):
    """ArgumentParser subclass converting parse failures into typed CLI errors."""

    def error(self, message: str) -> NoReturn:
        raise _CliUsageError(message)


def _add_global_flags(parser: argparse.ArgumentParser, *, suppress_defaults: bool) -> None:
    path_default: object = argparse.SUPPRESS if suppress_defaults else None
    flag_default: object = argparse.SUPPRESS if suppress_defaults else False
    parser.add_argument(
        "-C",
        "--directory",
        type=Path,
        default=path_default,
        help="Run as if started in <dir>.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        default=flag_default,
        help="Emit single-object ASCII JSON output.",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        default=flag_default,
        help="Print Python tracebacks on errors.",
    )


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level CLI parser with exact 3 subcommands: init, status, check."""
    root_parser = _BaaArgumentParser(
        prog=CLI_NAME,
        description="Markdown-first context governance and deterministic checks CLI.",
    )
    _add_global_flags(root_parser, suppress_defaults=False)
    root_parser.add_argument(
        "--version",
        action="store_true",
        help="Print the CLI version and exit.",
    )

    shared_parent = _BaaArgumentParser(add_help=False)
    _add_global_flags(shared_parent, suppress_defaults=True)

    subparsers = root_parser.add_subparsers(dest="command")

    init_parser = subparsers.add_parser(
        "init",
        parents=[shared_parent],
        help="Scaffold AGENTS.md, README.md, goat/ Markdown docs, and config.",
    )
    init_parser.add_argument(
        "--local",
        action="store_true",
        help="Scaffold inside goat/ only and exclude it via git info/exclude.",
    )
    init_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview initialization without writing files or changing git config.",
    )
    init_parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing scaffolded files.",
    )
    init_parser.add_argument(
        "--with",
        dest="with_caps",
        default=None,
        help="Comma-separated capabilities (specs,briefs,literature) or 'none' (default: specs).",
    )
    init_parser.add_argument(
        "--mode",
        choices=("cruise", "guided", "strict"),
        default="guided",
        help="Init-time control mode for LAWS.md, TRAIL.md, and [protected] (default: guided).",
    )
    init_parser.add_argument(
        "--reviewer",
        choices=("human", "agent", "both"),
        default=None,
        help="Init-time review policy (default: agent for cruise, both for guided/strict).",
    )
    init_parser.add_argument(
        "--protect-main",
        action="store_true",
        help="Opt in to branch-guard protection on main and master.",
    )
    init_parser.add_argument(
        "--protect-after-tag",
        default="",
        help="Activate branch-guard only after a git tag matches this glob pattern.",
    )

    status_parser = subparsers.add_parser(
        "status",
        parents=[shared_parent],
        help="Inspect repo health, derived goat/tracks/ states, and git summary (read-only).",
    )
    status_parser.add_argument(
        "--all",
        action="store_true",
        help="Include DONE items when listing goat/tracks/.",
    )
    status_parser.add_argument(
        "--map",
        action="store_true",
        help="Include a compact deterministic codebase symbol map.",
    )

    check_parser = subparsers.add_parser(
        "check",
        parents=[shared_parent],
        help="Run the 7 core checks and configured [commands].",
    )
    check_parser.add_argument(
        "--fast",
        action="store_true",
        help="Run fast pre-commit checks (skip gear-checks and [commands].full).",
    )
    check_parser.add_argument(
        "--only",
        default=None,
        help="Run a single core check or configured command by ID.",
    )
    check_parser.add_argument(
        "--allow-protected",
        action="store_true",
        help="Allow changes to files matching [protected].files.",
    )
    check_parser.add_argument(
        "--allow-main",
        action="store_true",
        help="Allow checks on a branch listed in [git].protect_branches.",
    )
    check_parser.add_argument(
        "--record",
        default=None,
        help="Record full check results to a plan track (e.g. build/<id>).",
    )
    check_parser.add_argument(
        "--base",
        default=None,
        help="Git base ref for PR/branch diff checks (protected-files and gear-checks).",
    )
    check_parser.add_argument(
        "--actor",
        default=None,
        help="Actor label recorded with --record (default: GOAT_ACTOR, git user.name, or agent).",
    )
    return root_parser


def _emit_error(
    message: str,
    *,
    fix: str | None,
    exit_code: ExitCode,
    wants_json: bool,
    wants_debug: bool,
) -> int:
    if wants_json:
        status_kind = "fail" if exit_code == ExitCode.FAIL else "error"
        result = GateResult(
            id="cli",
            status=status_kind,
            duration_ms=0,
            findings=(Finding(path=None, line=None, rule="cli-error", message=message, fix=fix),),
        )
        print(format_json_report("cli", [result], exit_code))
    else:
        print(format_error_text(message, fix=fix), file=sys.stderr)
    if wants_debug:
        traceback.print_exc(file=sys.stderr)
    return int(exit_code)


def _has_global_flag(argv_list: list[str], target_flag: str) -> bool:
    idx = 0
    while idx < len(argv_list):
        token = argv_list[idx]
        if token == "--":
            return False
        if token == target_flag:
            return True
        if token in _VALUE_FLAGS:
            idx += 2
            continue
        idx += 1
    return False


def _parse_with_capabilities(raw: object) -> tuple[str, ...] | None:
    if raw is None:
        return None
    if not isinstance(raw, str):
        raise ConfigError(
            "Invalid --with value: expected comma-separated capabilities or 'none'.",
            fix="Use --with specs,briefs,literature or --with none.",
        )
    parts = [item.strip() for item in raw.split(",")]
    if not raw.strip() or any(not item for item in parts):
        raise ConfigError(
            f"Invalid --with value: '{raw}'.",
            fix="Pass a comma-separated list from specs, briefs, literature, or 'none'.",
        )
    if "none" in parts:
        if len(parts) > 1:
            raise ConfigError(
                f"Invalid --with value: '{raw}' mixes 'none' with other capabilities.",
                fix="Pass '--with none' alone or list capabilities without 'none'.",
            )
        return ()
    valid = set(_VALID_CAPABILITY_ORDER)
    unknown = sorted(set(parts) - valid)
    if unknown:
        raise ConfigError(
            f"Unknown capability '{unknown[0]}' in --with.",
            fix="Use only: specs, briefs, literature, or none.",
        )
    selected = set(parts)
    return tuple(name for name in _VALID_CAPABILITY_ORDER if name in selected)


def main(argv: list[str] | None = None) -> int:
    """Run the Show Me The Goat CLI and return a strict 0/1/2 exit code."""
    configure_stdio()
    argv_list = list(sys.argv[1:] if argv is None else argv)
    wants_json = _has_global_flag(argv_list, "--json")
    wants_debug = _has_global_flag(argv_list, "--debug")

    parser = build_parser()
    try:
        ns = parser.parse_args(argv_list)
    except SystemExit as exc:
        return int(ExitCode.PASS) if exc.code in (None, 0) else int(ExitCode.ERROR)
    except BaaError as exc:
        return _emit_error(
            exc.message,
            fix=exc.fix,
            exit_code=exc.exit_code,
            wants_json=wants_json,
            wants_debug=wants_debug,
        )

    wants_json = bool(getattr(ns, "json", wants_json))
    wants_debug = bool(getattr(ns, "debug", wants_debug))

    if getattr(ns, "version", False):
        if wants_json:
            print(format_json_report("version", [GateResult("version", "pass", 0)], ExitCode.PASS))
        else:
            print(f"{CLI_NAME} {__version__}")
        return int(ExitCode.PASS)

    command: object = getattr(ns, "command", None)
    if command is None:
        print(parser.format_usage().rstrip())
        return int(ExitCode.PASS)

    target_dir_obj: object = getattr(ns, "directory", None)
    target_dir = target_dir_obj if isinstance(target_dir_obj, Path) else Path.cwd()

    try:
        if command == "init":
            capabilities = _parse_with_capabilities(getattr(ns, "with_caps", None))
            mode = cast(ControlMode, getattr(ns, "mode", "guided"))
            reviewer_obj: object = getattr(ns, "reviewer", None)
            reviewer = cast(ReviewerKind, reviewer_obj) if reviewer_obj is not None else None
            exit_code, results = run_init(
                target_dir,
                local=bool(getattr(ns, "local", False)),
                dry_run=bool(getattr(ns, "dry_run", False)),
                force=bool(getattr(ns, "force", False)),
                capabilities=capabilities,
                mode=mode,
                reviewer=reviewer,
                protect_main=bool(getattr(ns, "protect_main", False)),
                protect_after_tag=str(getattr(ns, "protect_after_tag", "")),
            )
            if wants_json:
                print(format_json_report("init", results, exit_code))
            else:
                print(format_check_text(results, exit_code))
            return int(exit_code)

        if command == "status":
            include_map = bool(getattr(ns, "map", False))
            exit_code, health, works, repo_info, codebase_map = run_status(
                target_dir,
                show_all=bool(getattr(ns, "all", False)),
                include_map=include_map,
            )
            if wants_json:
                print(
                    format_status_json(
                        health, works, repo_info, exit_code, codebase_map=codebase_map
                    )
                )
            else:
                print(
                    format_status_text(
                        health, works, repo_info, exit_code, codebase_map=codebase_map
                    )
                )
            return int(exit_code)

        if command == "check":
            fast = bool(getattr(ns, "fast", False))
            only_obj: object = getattr(ns, "only", None)
            only = only_obj if isinstance(only_obj, str) else None
            allow_protected = bool(getattr(ns, "allow_protected", False))
            allow_main = bool(getattr(ns, "allow_main", False))
            record_obj: object = getattr(ns, "record", None)
            record = record_obj if isinstance(record_obj, str) else None
            actor_obj: object = getattr(ns, "actor", None)
            actor = actor_obj if isinstance(actor_obj, str) else None
            base_obj: object = getattr(ns, "base", None)
            base = base_obj if isinstance(base_obj, str) else None
            exit_code, results = run_check(
                target_dir,
                fast=fast,
                only=only,
                allow_protected=allow_protected,
                allow_main=allow_main,
                record=record,
                actor=actor,
                base=base,
            )
            stage = "fast" if fast else "full"
            if wants_json:
                print(format_json_report(stage, results, exit_code))
            else:
                print(format_check_text(results, exit_code))
            return int(exit_code)
    except BaaError as exc:
        return _emit_error(
            exc.message,
            fix=exc.fix,
            exit_code=exc.exit_code,
            wants_json=wants_json,
            wants_debug=wants_debug,
        )
    except Exception as exc:
        return _emit_error(
            f"Unexpected error: {exc}",
            fix=f"Re-run with --debug or run '{CLI_NAME} --help'.",
            exit_code=ExitCode.ERROR,
            wants_json=wants_json,
            wants_debug=wants_debug,
        )

    return _emit_error(
        f"Unsupported command: {command}",
        fix=f"Run '{CLI_NAME} --help' for valid commands.",
        exit_code=ExitCode.ERROR,
        wants_json=wants_json,
        wants_debug=wants_debug,
    )
