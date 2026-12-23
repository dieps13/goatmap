"""Anti-skip CI aggregator verifying every expected job succeeded."""

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import cast


def _normalize_expected(expected_jobs: Sequence[str]) -> tuple[set[str] | None, str | None]:
    if not expected_jobs:
        return None, "Expected job list must not be empty."
    normalized: set[str] = set()
    for entry in expected_jobs:
        for part in entry.split(","):
            name = part.strip()
            if not name:
                return None, "Expected job names must be non-empty."
            normalized.add(name)
    if not normalized:
        return None, "Expected job list must not be empty."
    return normalized, None


def evaluate_ci_green(needs: object, expected_jobs: Sequence[str]) -> tuple[int, list[str]]:
    """Evaluate GitHub Actions needs JSON against an exact set of expected jobs.

    Returns (exit_code, messages):
      0 when observed job keys equal expected jobs exactly and every result is "success".
      1 when any job is non-success, missing, or unlisted.
      2 when expected_jobs or needs has an invalid shape or entry.
    """
    expected_set, err = _normalize_expected(expected_jobs)
    if err is not None or expected_set is None:
        return 2, [err or "Invalid expected job list."]

    if not isinstance(needs, dict):
        return 2, ["needs payload must be a JSON object mapping job names to objects."]

    needs_map = cast(dict[object, object], needs)
    observed: dict[str, str] = {}
    for raw_job, raw_meta in needs_map.items():
        if not isinstance(raw_job, str) or not raw_job.strip():
            return 2, ["Each job key in needs must be a non-empty string."]
        if not isinstance(raw_meta, dict):
            return 2, [f"Job entry '{raw_job}' in needs must be a JSON object."]
        meta_map = cast(dict[object, object], raw_meta)
        raw_result = meta_map.get("result")
        if not isinstance(raw_result, str) or not raw_result.strip():
            return 2, [f"Job entry '{raw_job}' is missing a non-empty string 'result'."]
        observed[raw_job] = raw_result

    observed_set = set(observed.keys())
    reasons: list[str] = []
    for job in sorted(expected_set - observed_set):
        reasons.append(f"Missing expected job: {job}")
    for job in sorted(observed_set - expected_set):
        reasons.append(f"Unlisted unexpected job: {job}")
    for job in sorted(observed_set):
        result = observed[job]
        if result != "success":
            reasons.append(f"Job '{job}' ended with result '{result}' (expected 'success').")

    if reasons:
        return 1, reasons

    summary = ", ".join(sorted(expected_set))
    return 0, [f"All {len(expected_set)} expected job(s) succeeded: {summary}."]


def _no_duplicate_keys_hook(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def _parse_json_strict(text: str) -> object:
    return json.loads(text, object_pairs_hook=_no_duplicate_keys_hook)


def _load_needs_payload(raw_arg: str) -> tuple[object, str | None]:
    if raw_arg == "-":
        try:
            raw_bytes = sys.stdin.buffer.read() if hasattr(sys.stdin, "buffer") else None
            text = (
                raw_bytes.decode("utf-8-sig")
                if raw_bytes is not None
                else sys.stdin.read().lstrip("\ufeff")
            )
        except (OSError, UnicodeError) as exc:
            return None, f"Failed to read needs JSON from stdin: {exc}"
        try:
            return _parse_json_strict(text), None
        except (json.JSONDecodeError, ValueError) as exc:
            return None, f"Malformed JSON on stdin: {exc}"

    if "\x00" in raw_arg:
        return None, "Needs JSON argument contains an embedded NUL byte."

    stripped = raw_arg.lstrip()
    if stripped.startswith("{") or stripped.startswith("["):
        try:
            return _parse_json_strict(raw_arg), None
        except (json.JSONDecodeError, ValueError) as inline_exc:
            return None, f"Malformed inline JSON: {inline_exc}"

    path = Path(raw_arg)
    try:
        is_file = path.is_file()
    except (OSError, ValueError) as exc:
        return None, f"Invalid needs JSON path '{raw_arg}': {exc}"
    if is_file:
        try:
            text = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError) as exc:
            return None, f"Failed to read needs JSON file '{raw_arg}': {exc}"
        try:
            return _parse_json_strict(text), None
        except (json.JSONDecodeError, ValueError) as exc:
            return None, f"Malformed JSON in file '{raw_arg}': {exc}"

    try:
        return _parse_json_strict(raw_arg), None
    except (json.JSONDecodeError, ValueError):
        return None, f"Failed to read needs JSON file '{raw_arg}': file not found."


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Fail closed unless every expected GitHub Actions job succeeded.",
    )
    parser.add_argument(
        "--expect",
        action="append",
        required=True,
        help="Expected job name (repeatable or comma-separated).",
    )
    parser.add_argument(
        "--needs-json",
        required=True,
        help="Inline JSON object, path to UTF-8 JSON file, or '-' for stdin.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entry point returning strict exit codes 0, 1, or 2."""
    parser = _build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        code = exc.code
        return code if isinstance(code, int) else 2

    expected_set, exp_err = _normalize_expected(args.expect)
    if exp_err is not None or expected_set is None:
        print(f"[ERR] {exp_err or 'Invalid --expect argument.'}", file=sys.stderr)
        return 2

    needs, load_err = _load_needs_payload(args.needs_json)
    if load_err is not None:
        print(f"[ERR] {load_err}", file=sys.stderr)
        return 2

    exit_code, messages = evaluate_ci_green(needs, sorted(expected_set))
    if exit_code == 0:
        for msg in messages:
            print(f"[PASS] {msg}")
    elif exit_code == 1:
        for msg in messages:
            print(f"[FAIL] {msg}", file=sys.stderr)
    else:
        for msg in messages:
            print(f"[ERR] {msg}", file=sys.stderr)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
