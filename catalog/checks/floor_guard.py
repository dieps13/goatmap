"""Catalog check: block newly added lint suppressions and empty except-pass stubs."""

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
_CODE_SUFFIXES = frozenset({".py", ".ts", ".tsx", ".js", ".jsx", ".go", ".rs"})
_SKIP_PREFIXES = ("tests/", "goat/tools/checks/")
_HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")
_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("noqa-suppression", re.compile(r"#\s*noqa\b")),
    ("type-ignore-suppression", re.compile(r"#\s*type:\s*ignore\b")),
    ("ts-ignore-suppression", re.compile(r"@ts-(?:ignore|expect-error)\b")),
    ("eslint-disable-suppression", re.compile(r"\beslint-disable\b")),
    ("swallowed-except-pass", re.compile(r"\bexcept(?:\s+Exception)?\s*:\s*pass\b")),
)


def _run_git(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=ROOT,
        shell=False,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=15.0,
        check=False,
    )


def main() -> int:
    try:
        head_proc = _run_git(["rev-parse", "--verify", "--quiet", "HEAD"])
        diff_args = (
            ["diff", "--unified=0", "HEAD", "--"]
            if head_proc.returncode == 0
            else ["diff", "--cached", "--unified=0", "--"]
        )
        diff_proc = _run_git(diff_args)
    except OSError as exc:
        print(f"floor_guard: git failed: {exc}", file=sys.stderr)
        return 2

    if diff_proc.returncode != 0:
        detail = diff_proc.stderr.strip() or f"exit {diff_proc.returncode}"
        print(f"floor_guard: git diff failed: {detail}", file=sys.stderr)
        return 2

    findings: list[str] = []
    current_path = ""
    line_no = 0
    for raw_line in diff_proc.stdout.splitlines():
        if raw_line.startswith("+++ b/"):
            current_path = raw_line[6:].replace("\\", "/")
            line_no = 0
            continue
        if raw_line.startswith("+++ "):
            current_path = ""
            continue
        hunk = _HUNK_RE.match(raw_line)
        if hunk is not None:
            line_no = int(hunk.group(1))
            continue
        if not raw_line.startswith("+") or raw_line.startswith("+++"):
            continue
        if (
            not current_path
            or Path(current_path).suffix.lower() not in _CODE_SUFFIXES
            or current_path.startswith(_SKIP_PREFIXES)
        ):
            line_no += 1
            continue
        added = raw_line[1:]
        for rule_id, pattern in _PATTERNS:
            if pattern.search(added):
                findings.append(f"{current_path}:{line_no}: {rule_id}")
        line_no += 1

    if findings:
        for item in findings:
            print(item, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
