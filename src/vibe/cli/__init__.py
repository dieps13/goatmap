"""CLI entry point for Vibe."""

import argparse
import sys
import traceback
from pathlib import Path
from typing import NoReturn, cast

from vibe.cli.check_cmd import run_check
from vibe.cli.doctor import (
    run_doctor,
    run_doctor_converge,
    run_doctor_work,
    run_doctor_work_reports,
    run_doctor_worktree,
)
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
from vibe.cli.memory_cmd import (
    run_memory_add,
    run_memory_doctor,
    run_memory_history,
    run_memory_recall,
    run_memory_supersede,
)
from vibe.core import (
    CLI_NAME,
    DEFAULT_MAP_BUDGET,
    DEFAULT_RECALL_TOKEN_BUDGET,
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
    check_parser.add_argument(
        "--parallel",
        action="store_true",
        help="Signal parallel execution for the worktree-guard gate.",
    )
    check_parser.add_argument(
        "--reuse-verdict",
        action="store_true",
        help="Reuse cached passing stage verdicts keyed by git patch-id --stable.",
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
    doctor_parser.add_argument(
        "--worktree",
        action="store_true",
        help="Inspect git worktree state, conditional guard, and porcelain list.",
    )
    doctor_parser.add_argument(
        "--parallel",
        action="store_true",
        help="Signal parallel execution for --worktree guard evaluation.",
    )
    doctor_parser.add_argument(
        "--review-base",
        default=None,
        help="Ancestor git ref for --worktree merge status and review package.",
    )
    doctor_parser.add_argument(
        "--converge",
        type=Path,
        default=None,
        help="Audit repository convergence against a spec Markdown file.",
    )
    doctor_parser.add_argument(
        "--plan",
        type=Path,
        default=None,
        help="Optional .vibe/work/ plan.md file for --converge Owns checks.",
    )
    doctor_parser.add_argument(
        "--base",
        default=None,
        help="Optional git base ref for --converge diff checks.",
    )
    doctor_parser.add_argument(
        "--append-to",
        type=Path,
        default=None,
        help="Optional .vibe/work/ report file for append-only --converge findings.",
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
    memory_parser = subparsers.add_parser(
        "memory",
        parents=[shared_parent],
        help="Manage scoped immutable Markdown notes under .vibe/memory/.",
    )
    memory_subparsers = memory_parser.add_subparsers(dest="memory_command")
    memory_add_parser = memory_subparsers.add_parser(
        "add",
        parents=[shared_parent],
        help="Add an immutable memory entry to project or team scope.",
    )
    memory_add_parser.add_argument(
        "--scope",
        choices=("project", "team"),
        required=True,
        help="Target memory scope (project is gitignored; team is tracked).",
    )
    memory_add_parser.add_argument(
        "--body",
        default=None,
        help="Inline Markdown entry body (mutually exclusive with --file).",
    )
    memory_add_parser.add_argument(
        "--file",
        type=Path,
        default=None,
        help="UTF-8 file inside the repository containing the entry body.",
    )
    memory_add_parser.add_argument(
        "--tag",
        action="append",
        default=[],
        help="Lowercase tag token (repeatable).",
    )
    memory_recall_parser = memory_subparsers.add_parser(
        "recall",
        parents=[shared_parent],
        help="Recall relevant active memory entries within token budget.",
    )
    memory_recall_parser.add_argument("query", help="Search query text.")
    memory_recall_parser.add_argument(
        "--scope",
        choices=("project", "team"),
        default=None,
        help="Optional scope filter.",
    )
    memory_recall_parser.add_argument(
        "--max-tokens",
        type=int,
        default=DEFAULT_RECALL_TOKEN_BUDGET,
        help=f"Maximum recall budget in tokens (default: {DEFAULT_RECALL_TOKEN_BUDGET}).",
    )
    memory_recall_parser.add_argument(
        "--no-fence",
        action="store_true",
        help="Emit recall text without content-hash nonce fence markers.",
    )
    memory_supersede_parser = memory_subparsers.add_parser(
        "supersede",
        parents=[shared_parent],
        help="Supersede an existing memory entry with a new immutable entry.",
    )
    memory_supersede_parser.add_argument("old_id", help="ID of the entry to supersede.")
    memory_supersede_parser.add_argument(
        "--body",
        default=None,
        help="Inline Markdown entry body (mutually exclusive with --file).",
    )
    memory_supersede_parser.add_argument(
        "--file",
        type=Path,
        default=None,
        help="UTF-8 file inside the repository containing the entry body.",
    )
    memory_supersede_parser.add_argument(
        "--tag",
        action="append",
        default=[],
        help="Lowercase tag token (repeatable).",
    )
    memory_history_parser = memory_subparsers.add_parser(
        "history",
        parents=[shared_parent],
        help="Show the supersedes lineage chain for an entry ID.",
    )
    memory_history_parser.add_argument("entry_id", help="Entry ID to inspect.")
    memory_subparsers.add_parser(
        "doctor",
        parents=[shared_parent],
        help="Validate both memory scopes and project .gitignore coverage.",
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


_VALUE_FLAGS = frozenset({
    "-C",
    "--directory",
    "--stage",
    "--gate",
    "--base",
    "--record",
    "--commit-msg-file",
    "--review-base",
    "--converge",
    "--plan",
    "--append-to",
    "--budget",
    "--scope",
    "--body",
    "--file",
    "--tag",
    "--max-tokens",
})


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


def main(argv: list[str] | None = None) -> int:
    """Run the Vibe CLI and return a strict 0/1/2 exit code."""
    configure_stdio()
    argv_list = list(sys.argv[1:] if argv is None else argv)
    wants_json = _has_global_flag(argv_list, "--json")
    wants_debug = _has_global_flag(argv_list, "--debug")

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
        parallel = bool(getattr(ns, "parallel", False))
        reuse_verdict = bool(getattr(ns, "reuse_verdict", False))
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
                parallel=parallel,
                reuse_verdict=reuse_verdict,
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
        wants_worktree = bool(getattr(ns, "worktree", False))
        wants_parallel = bool(getattr(ns, "parallel", False))
        review_base_obj: object = getattr(ns, "review_base", None)
        review_base = review_base_obj if isinstance(review_base_obj, str) else None
        converge_obj: object = getattr(ns, "converge", None)
        converge_spec = converge_obj if isinstance(converge_obj, Path) else None
        plan_obj: object = getattr(ns, "plan", None)
        plan_path = plan_obj if isinstance(plan_obj, Path) else None
        base_obj: object = getattr(ns, "base", None)
        base_ref = base_obj if isinstance(base_obj, str) else None
        append_obj: object = getattr(ns, "append_to", None)
        append_to = append_obj if isinstance(append_obj, Path) else None

        active_modes = sum((wants_work, wants_worktree, converge_spec is not None))
        if active_modes > 1:
            return _emit_error(
                "--work, --worktree, and --converge are mutually exclusive.",
                fix=f"Pass only one mode flag (see '{CLI_NAME} doctor --help').",
                exit_code=ExitCode.ERROR,
                wants_json=wants_json,
                wants_debug=wants_debug,
            )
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
        if (wants_parallel or review_base is not None) and not wants_worktree:
            return _emit_error(
                "--parallel and --review-base require --worktree.",
                fix=f"Run '{CLI_NAME} doctor --worktree' with those flags.",
                exit_code=ExitCode.ERROR,
                wants_json=wants_json,
                wants_debug=wants_debug,
            )
        if (
            plan_path is not None or base_ref is not None or append_to is not None
        ) and converge_spec is None:
            return _emit_error(
                "--plan, --base, and --append-to require --converge <spec>.",
                fix=f"Run '{CLI_NAME} doctor --converge <spec>' with those flags.",
                exit_code=ExitCode.ERROR,
                wants_json=wants_json,
                wants_debug=wants_debug,
            )
        if base_ref is not None and plan_path is None:
            return _emit_error(
                "--base requires --plan <plan.md> with --converge.",
                fix=f"Pass --plan <plan.md> alongside --base (see '{CLI_NAME} doctor --help').",
                exit_code=ExitCode.ERROR,
                wants_json=wants_json,
                wants_debug=wants_debug,
            )

        if wants_work:
            doctor_stage = "doctor-work"
        elif wants_worktree:
            doctor_stage = "doctor-worktree"
        elif converge_spec is not None:
            doctor_stage = "doctor-converge"
        else:
            doctor_stage = "doctor"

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
            if wants_work:
                exit_code, results = run_doctor_work(target_dir)
            elif wants_worktree:
                exit_code, results = run_doctor_worktree(
                    target_dir,
                    parallel=wants_parallel,
                    review_base=review_base,
                )
            elif converge_spec is not None:
                exit_code, results = run_doctor_converge(
                    target_dir,
                    spec_path=converge_spec,
                    plan_path=plan_path,
                    base_ref=base_ref,
                    append_to=append_to,
                )
            else:
                exit_code, results = run_doctor(target_dir)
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

    if command == "memory":
        target_dir_obj: object = getattr(ns, "directory", None)
        target_dir = target_dir_obj if isinstance(target_dir_obj, Path) else Path.cwd()
        mem_cmd_obj: object = getattr(ns, "memory_command", None)
        mem_cmd = mem_cmd_obj if isinstance(mem_cmd_obj, str) else None
        if mem_cmd is None:
            return _emit_error(
                "Missing memory subcommand.",
                fix=(
                    f"Run '{CLI_NAME} memory --help' "
                    "(valid: add, recall, supersede, history, doctor)."
                ),
                exit_code=ExitCode.ERROR,
                wants_json=wants_json,
                wants_debug=wants_debug,
            )
        try:
            if mem_cmd == "add":
                scope_val = str(getattr(ns, "scope", ""))
                body_obj: object = getattr(ns, "body", None)
                body_val = body_obj if isinstance(body_obj, str) else None
                file_obj: object = getattr(ns, "file", None)
                file_val = file_obj if isinstance(file_obj, Path) else None
                tags_obj: object = getattr(ns, "tag", [])
                tags_val = (
                    tuple(str(item) for item in cast(list[object], tags_obj))
                    if isinstance(tags_obj, list)
                    else ()
                )
                exit_code, results = run_memory_add(
                    target_dir,
                    scope=scope_val,
                    body=body_val,
                    file_path=file_val,
                    tags=tags_val,
                )
            elif mem_cmd == "supersede":
                old_id_val = str(getattr(ns, "old_id", ""))
                body_obj = getattr(ns, "body", None)
                body_val = body_obj if isinstance(body_obj, str) else None
                file_obj = getattr(ns, "file", None)
                file_val = file_obj if isinstance(file_obj, Path) else None
                tags_obj = getattr(ns, "tag", [])
                tags_val = (
                    tuple(str(item) for item in cast(list[object], tags_obj))
                    if isinstance(tags_obj, list)
                    else ()
                )
                exit_code, results = run_memory_supersede(
                    target_dir,
                    old_id=old_id_val,
                    body=body_val,
                    file_path=file_val,
                    tags=tags_val,
                )
            elif mem_cmd == "recall":
                query_val = str(getattr(ns, "query", ""))
                scope_obj: object = getattr(ns, "scope", None)
                scope_opt = scope_obj if isinstance(scope_obj, str) else None
                max_tokens_obj: object = getattr(ns, "max_tokens", DEFAULT_RECALL_TOKEN_BUDGET)
                max_tokens_val = (
                    max_tokens_obj
                    if isinstance(max_tokens_obj, int)
                    else DEFAULT_RECALL_TOKEN_BUDGET
                )
                no_fence = bool(getattr(ns, "no_fence", False))
                exit_code, rendered, results = run_memory_recall(
                    target_dir,
                    query=query_val,
                    scope=scope_opt,
                    max_tokens=max_tokens_val,
                    fence=not no_fence,
                )
                if wants_json:
                    print(format_json_report("memory-recall", results, exit_code))
                elif exit_code == ExitCode.PASS:
                    print(rendered)
                else:
                    print(format_doctor_text(results, exit_code), file=sys.stderr)
                return int(exit_code)
            elif mem_cmd == "history":
                entry_id_val = str(getattr(ns, "entry_id", ""))
                exit_code, results = run_memory_history(target_dir, entry_id=entry_id_val)
            elif mem_cmd == "doctor":
                exit_code, results = run_memory_doctor(target_dir)
            else:
                return _emit_error(
                    f"Unsupported memory subcommand: {mem_cmd}",
                    fix=f"Run '{CLI_NAME} memory --help' for valid subcommands.",
                    exit_code=ExitCode.ERROR,
                    wants_json=wants_json,
                    wants_debug=wants_debug,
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
            print(format_json_report(f"memory-{mem_cmd}", results, exit_code))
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
