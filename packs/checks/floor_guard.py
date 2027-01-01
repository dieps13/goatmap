"""Pack check: block newly added lint suppressions and empty except-pass stubs."""

import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_CODE_SUFFIXES = frozenset({".py", ".ts", ".tsx", ".js", ".jsx", ".go", ".rs"})
_SKIP_PREFIXES = ("tests/", "goat/gear/")
_BINARY_PROBE_BYTES = 8192
_HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")
_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("noqa-suppression", re.compile(r"#\s*noqa\b")),
    ("type-ignore-suppression", re.compile(r"#\s*type:\s*ignore\b")),
    ("ts-ignore-suppression", re.compile(r"@ts-(?:ignore|expect-error)\b")),
    ("eslint-disable-suppression", re.compile(r"\beslint-disable\b")),
    ("swallowed-except-pass", re.compile(r"\bexcept(?:\s+Exception)?\s*:\s*pass\b")),
)


def _run_git(args: list[str]) -> subprocess.CompletedProcess[str]:
    env = {
        **os.environ,
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_OPTIONAL_LOCKS": "0",
    }
    return subprocess.run(
        ["git", *args],
        cwd=ROOT,
        env=env,
        shell=False,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=15.0,
        check=False,
    )


def _scan_line(current_path: str, line_no: int, text: str, findings: list[str]) -> None:
    for rule_id, pattern in _PATTERNS:
        if pattern.search(text):
            findings.append(f"{current_path}:{line_no}: {rule_id}")


def _should_scan(rel: str) -> bool:
    return (
        bool(rel)
        and Path(rel).suffix.lower() in _CODE_SUFFIXES
        and not rel.startswith(_SKIP_PREFIXES)
    )


def main() -> int:
    try:
        head_proc = _run_git(["rev-parse", "--verify", "--quiet", "HEAD"])
        base_ref = os.environ.get("GOAT_BASE_REF", "").strip()
        if base_ref and head_proc.returncode == 0:
            if base_ref.startswith("-") or any(ord(ch) < 32 or ord(ch) == 127 for ch in base_ref):
                print(f"floor_guard: invalid GOAT_BASE_REF: '{base_ref}'", file=sys.stderr)
                return 2
            verify_proc = _run_git(["rev-parse", "--verify", "--quiet", f"{base_ref}^{{commit}}"])
            if verify_proc.returncode != 0:
                print(
                    f"floor_guard: GOAT_BASE_REF commit not found: '{base_ref}'",
                    file=sys.stderr,
                )
                return 2
            mb_proc = _run_git(["merge-base", base_ref, "HEAD"])
            mb_sha = mb_proc.stdout.strip()
            diff_target = mb_sha if (mb_proc.returncode == 0 and mb_sha) else base_ref
            diff_args = ["diff", "--unified=0", diff_target, "--"]
        else:
            diff_args = (
                ["diff", "--unified=0", "HEAD", "--"]
                if head_proc.returncode == 0
                else ["diff", "--cached", "--unified=0", "--"]
            )
        diff_proc = _run_git(diff_args)
        untracked_proc = _run_git(["ls-files", "-z", "--others", "--exclude-standard"])
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"floor_guard: git failed: {exc}", file=sys.stderr)
        return 2

    if diff_proc.returncode != 0:
        detail = diff_proc.stderr.strip() or f"exit {diff_proc.returncode}"
        print(f"floor_guard: git diff failed: {detail}", file=sys.stderr)
        return 2
    if untracked_proc.returncode != 0:
        detail = untracked_proc.stderr.strip() or f"exit {untracked_proc.returncode}"
        print(f"floor_guard: git ls-files failed: {detail}", file=sys.stderr)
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
        if not _should_scan(current_path):
            line_no += 1
            continue
        _scan_line(current_path, line_no, raw_line[1:], findings)
        line_no += 1

    for raw_entry in untracked_proc.stdout.split("\0"):
        if not raw_entry:
            continue
        rel = raw_entry.replace("\\", "/")
        if not _should_scan(rel):
            continue
        path = ROOT / rel
        if path.is_symlink() or not path.is_file():
            continue
        try:
            raw = path.read_bytes()
        except OSError as exc:
            print(f"floor_guard: cannot read {rel}: {exc}", file=sys.stderr)
            return 2
        if b"\x00" in raw[:_BINARY_PROBE_BYTES]:
            continue
        text = raw.decode("utf-8-sig", errors="replace")
        for idx, line in enumerate(text.splitlines(), start=1):
            _scan_line(rel, idx, line, findings)

    if findings:
        for item in findings:
            print(item, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
