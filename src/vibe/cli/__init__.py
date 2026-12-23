"""CLI entry point for Vibe."""

import argparse
import sys
import traceback
from pathlib import Path
from typing import NoReturn

from vibe.cli.check_cmd import run_check
from vibe.cli.doctor import run_doctor, run_doctor_work, run_doctor_work_reports
from vibe.cli.formatters import (
    configure_stdio,
    format_check_text,
    format_doctor_text,
    format_error_text,
    format_json_report,
    format_work_mermaid,
)
from vibe.cli.init_cmd import run_init
from vibe.cli.map_cmd import run_map
from vibe.core import (
    CLI_NAME,
    DEFAULT_MAP_BUDGET,
    ExitCode,
    Finding,
    GateResult,
    VibeError,
    __version__,
    format_codebase_map_json,
    format_codebase_map_text,
)
from vibe.gates import GateStage

__all__ = ["build_parser", "main"]


class _CliUsageError(VibeError):
    """Raised when argparse encounters invalid flags or arguments."""

    def __init__(self, message: str) -> None:
        super().__init__(
            message,
            fix=f"Run '{CLI_NAME} --help' for valid flags and commands.",
            exit_code=ExitCode.ERROR,
        )


class _VibeArgumentParser(argparse.ArgumentParser):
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
        "--non-interactive",
        action="store_true",
        default=flag_default,
        help="Disable interactive prompts unconditionally.",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        default=flag_default,
        help="Print Python tracebacks on errors.",
    )


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level CLI parser with shared global flags."""
    root_parser = _VibeArgumentParser(
        prog=CLI_NAME,
        description="Deterministic agent-first harness CLI.",
    )
    _add_global_flags(root_parser, suppress_defaults=False)
    root_parser.add_argument(
        "--version",
        action="store_true",
        help="Print the CLI version and exit.",
    )

    shared_parent = _VibeArgumentParser(add_help=False)
    _add_global_flags(shared_parent, suppress_defaults=True)

    subparsers = root_parser.add_subparsers(dest="command")
    init_parser = subparsers.add_parser(
        "init",
        parents=[shared_parent],
        help="Scaffold governance files, manifest ledger, and optional git hooks.",
    )
    init_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview initialization without writing files or changing git config.",
    )
    init_parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite modified or unmanaged files and regenerate an invalid manifest.",
    )
    init_parser.add_argument(
        "--with-docs",
        action="store_true",
        help=(
            "Also scaffold starter RULES.md, docs/rules/swarm.md, "
            "and docs/{decisions,specs,rfcs} templates."
        ),
    )
    init_parser.add_argument(
        "--install-hooks",
        action="store_true",
        help="Set git core.hooksPath to .githooks.",
    )
    init_parser.add_argument(
        "--with-commit-hook",
        action="store_true",
        help="Also scaffold .githooks/commit-msg invoking commit-check.",
    )
    init_parser.add_argument(
        "--local",
        action="store_true",
        help="Attach inside .vibe/ only using git info/exclude without modifying tracked files.",
    )
    check_parser = subparsers.add_parser(
        "check",
        parents=[shared_parent],
        help="Run deterministic context and safety gates.",
    )
    check_parser.add_argument(
        "--stage",
        choices=("fast", "full"),
        default="full",
        help="Verification stage to run (default: full).",
    )
    check_parser.add_argument(
        "--gate",
        default=None,
        help="Run a single gate by ID.",
    )
    check_parser.add_argument(
        "--base",
        default=None,
        help="Git base ref for diff-scoped gates.",
    )
    check_parser.add_argument(
        "--allow-config-change",
        action="store_true",
        help="Allow changes to protected configuration files.",
    )
    check_parser.add_argument(
        "--record",
        type=Path,
        default=None,
        help="Write sanitized verification log and JSON evidence under <work-dir>/evidence/.",
    )
    check_parser.add_argument(
        "--expect-fail",
        action="store_true",
        help="Capture red reproduction proof with --record; exit 0 only when check fails.",
    )
    check_parser.add_argument(
        "--commit-msg-file",
        type=Path,
        default=None,
        help="Commit message file path for the commit-check gate.",
    )
    doctor_parser = subparsers.add_parser(
        "doctor",
        parents=[shared_parent],
        help="Validate configuration, manifest integrity, hooks, and tools.",
    )
    doctor_parser.add_argument(
        "--work",
        action="store_true",
        help="Inspect local .vibe/work build/legacy plans and debug/ findings.tsv ledgers.",
    )
    doctor_parser.add_argument(
        "--mermaid",
        action="store_true",
        help="Emit a Mermaid flowchart LR DAG for .vibe/work items (requires --work).",
    )
    map_parser = subparsers.add_parser(
        "map",
        parents=[shared_parent],
        help="Emit a compact deterministic symbol map of the repository.",
    )
    map_parser.add_argument(
        "--budget",
        type=int,
        default=DEFAULT_MAP_BUDGET,
        help=f"Maximum map body size in UTF-8 bytes (default: {DEFAULT_MAP_BUDGET}).",
    )
    map_parser.add_argument(
        "--no-fence",
        action="store_true",
        help="Emit map body without content-hash nonce fence markers.",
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


def main(argv: list[str] | None = None) -> int:
    """Run the Vibe CLI and return a strict 0/1/2 exit code."""
    configure_stdio()
    argv_list = list(sys.argv[1:] if argv is None else argv)
    wants_json = "--json" in argv_list
    wants_debug = "--debug" in argv_list

    parser = build_parser()
    try:
        ns = parser.parse_args(argv_list)
    except SystemExit as exc:
        return int(ExitCode.PASS) if exc.code in (None, 0) else int(ExitCode.ERROR)
    except VibeError as exc:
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
            result = GateResult("version", "pass", 0)
            print(format_json_report("version", [result], ExitCode.PASS))
        else:
            print(f"{CLI_NAME} {__version__}")
        return int(ExitCode.PASS)

    command: object = getattr(ns, "command", None)
    if command is None:
        print(parser.format_usage().rstrip())
        return int(ExitCode.PASS)

    if command == "init":
        target_dir_obj: object = getattr(ns, "directory", None)
        target_dir = target_dir_obj if isinstance(target_dir_obj, Path) else Path.cwd()
        dry_run = bool(getattr(ns, "dry_run", False))
        force = bool(getattr(ns, "force", False))
        with_docs = bool(getattr(ns, "with_docs", False))
        install_hooks = bool(getattr(ns, "install_hooks", False))
        with_commit_hook = bool(getattr(ns, "with_commit_hook", False))
        local = bool(getattr(ns, "local", False))
        try:
            exit_code, results = run_init(
                target_dir,
                dry_run=dry_run,
                force=force,
                with_docs=with_docs,
                install_hooks=install_hooks,
                with_commit_hook=with_commit_hook,
                local=local,
            )
        except VibeError as exc:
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

        if wants_json:
            print(format_json_report("init", results, exit_code))
        else:
            print(format_doctor_text(results, exit_code))
        return int(exit_code)

    if command == "check":
        target_dir_obj: object = getattr(ns, "directory", None)
        target_dir = target_dir_obj if isinstance(target_dir_obj, Path) else Path.cwd()
        stage_raw = str(getattr(ns, "stage", "full"))
        stage: GateStage = "fast" if stage_raw == "fast" else "full"
        gate_obj: object = getattr(ns, "gate", None)
        gate_id = gate_obj if isinstance(gate_obj, str) else None
        base_obj: object = getattr(ns, "base", None)
        base_ref = base_obj if isinstance(base_obj, str) else None
        allow_config_change = bool(getattr(ns, "allow_config_change", False))
        record_obj: object = getattr(ns, "record", None)
        record_dir = record_obj if isinstance(record_obj, Path) else None
        expect_fail = bool(getattr(ns, "expect_fail", False))
        commit_msg_obj: object = getattr(ns, "commit_msg_file", None)
        commit_msg_file = commit_msg_obj if isinstance(commit_msg_obj, Path) else None
        if expect_fail and record_dir is None:
            return _emit_error(
                "--expect-fail requires --record <work-dir>.",
                fix=(
                    "Pass --record <work-dir> alongside --expect-fail "
                    f"(see '{CLI_NAME} check --help')."
                ),
                exit_code=ExitCode.ERROR,
                wants_json=wants_json,
                wants_debug=wants_debug,
            )
        try:
            exit_code, results = run_check(
                target_dir,
                stage=stage,
                gate=gate_id,
                base=base_ref,
                allow_config_change=allow_config_change,
                record_dir=record_dir,
                expect_fail=expect_fail,
                commit_msg_file=commit_msg_file,
            )
        except VibeError as exc:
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

        if wants_json:
            print(format_json_report(stage, results, exit_code))
        else:
            print(format_check_text(results, exit_code))
        return int(exit_code)

    if command == "doctor":
        target_dir_obj: object = getattr(ns, "directory", None)
        target_dir = target_dir_obj if isinstance(target_dir_obj, Path) else Path.cwd()
        wants_work = bool(getattr(ns, "work", False))
        wants_mermaid = bool(getattr(ns, "mermaid", False))
        if wants_mermaid and not wants_work:
            return _emit_error(
                "--mermaid requires --work.",
                fix=f"Run '{CLI_NAME} doctor --work --mermaid'.",
                exit_code=ExitCode.ERROR,
                wants_json=wants_json,
                wants_debug=wants_debug,
            )
        if wants_mermaid and wants_json:
            return _emit_error(
                "--mermaid cannot be combined with --json.",
                fix="Pass either --mermaid or --json, not both.",
                exit_code=ExitCode.ERROR,
                wants_json=wants_json,
                wants_debug=wants_debug,
            )
        doctor_stage = "doctor-work" if wants_work else "doctor"
        try:
            if wants_mermaid:
                exit_code, results, reports = run_doctor_work_reports(target_dir)
                print(
                    format_work_mermaid(
                        [(r.work_id, r.status, r.depends_on) for r in reports]
                    )
                )
                if exit_code != ExitCode.PASS:
                    print(format_doctor_text(results, exit_code), file=sys.stderr)
                return int(exit_code)
            exit_code, results = (
                run_doctor_work(target_dir) if wants_work else run_doctor(target_dir)
            )
        except VibeError as exc:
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

        if wants_json:
            print(format_json_report(doctor_stage, results, exit_code))
        else:
            print(format_doctor_text(results, exit_code))
        return int(exit_code)

    if command == "map":
        target_dir_obj: object = getattr(ns, "directory", None)
        target_dir = target_dir_obj if isinstance(target_dir_obj, Path) else Path.cwd()
        budget_obj: object = getattr(ns, "budget", DEFAULT_MAP_BUDGET)
        budget_bytes = budget_obj if isinstance(budget_obj, int) else DEFAULT_MAP_BUDGET
        no_fence = bool(getattr(ns, "no_fence", False))
        try:
            exit_code, map_result = run_map(target_dir, budget_bytes=budget_bytes)
        except VibeError as exc:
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

        if wants_json:
            print(format_codebase_map_json(map_result))
        else:
            print(format_codebase_map_text(map_result, fence=not no_fence))
        return int(exit_code)

    return _emit_error(
        f"Unsupported command: {command}",
        fix=f"Run '{CLI_NAME} --help' for valid commands.",
        exit_code=ExitCode.ERROR,
        wants_json=wants_json,
        wants_debug=wants_debug,
    )
