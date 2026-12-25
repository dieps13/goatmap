"""Catalog check: block hardcoded user-specific local filesystem paths."""

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_SCAN_SUFFIXES = frozenset(
    {
        ".py",
        ".ts",
        ".tsx",
        ".js",
        ".jsx",
        ".go",
        ".rs",
        ".sh",
        ".ps1",
        ".toml",
        ".yml",
        ".yaml",
        ".json",
        ".ini",
        ".cfg",
        ".ipynb",
    }
)
_SKIP_PREFIXES = (
    "tests/",
    "goat/gear/",
    "goat/camp/",
    "literature/archive/",
    "goat/literature/archive/",
)
_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "windows-user-path",
        re.compile(
            r"(?i)(?:^|[^A-Za-z0-9_])[A-Z]:[/\\]{1,2}Users[/\\]{1,2}[A-Za-z0-9][A-Za-z0-9._-]*"
        ),
    ),
    (
        "macos-user-path",
        re.compile(r"(?:^|[^A-Za-z0-9._-])/Users/[A-Za-z0-9][A-Za-z0-9._-]*"),
    ),
    (
        "linux-home-path",
        re.compile(r"(?:^|[^A-Za-z0-9._-])/home/[A-Za-z0-9][A-Za-z0-9._-]*"),
    ),
    (
        "wsl-user-path",
        re.compile(r"(?:^|[^A-Za-z0-9._-])/mnt/[a-zA-Z]/Users/[A-Za-z0-9][A-Za-z0-9._-]*"),
    ),
)


def _list_repo_files() -> list[str]:
    proc = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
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
    if proc.returncode != 0:
        detail = proc.stderr.strip() or f"exit {proc.returncode}"
        raise RuntimeError(f"git ls-files failed: {detail}")
    return [entry.replace("\\", "/") for entry in proc.stdout.split("\0") if entry]


def _should_scan(rel: str) -> bool:
    if rel.startswith(_SKIP_PREFIXES):
        return False
    path = Path(rel)
    if path.name == ".env.example":
        return True
    return path.suffix.lower() in _SCAN_SUFFIXES


def main() -> int:
    try:
        repo_files = _list_repo_files()
    except (OSError, RuntimeError) as exc:
        print(f"no_local_paths: {exc}", file=sys.stderr)
        return 2

    findings: list[str] = []
    for rel in sorted(repo_files):
        if not _should_scan(rel):
            continue
        path = ROOT / rel
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError) as exc:
            print(f"no_local_paths: cannot read {rel}: {exc}", file=sys.stderr)
            return 2
        for line_no, line in enumerate(text.splitlines(), start=1):
            for rule_id, pattern in _PATTERNS:
                if pattern.search(line):
                    findings.append(f"{rel}:{line_no}: {rule_id}")

    if findings:
        for item in findings:
            print(item, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
