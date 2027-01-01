"""Pack check: block emojis and non-ASCII bytes outside localization paths."""

import os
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
        ".md",
        ".toml",
        ".yml",
        ".yaml",
        ".json",
        ".tmpl",
    }
)
_SKIP_PREFIXES = (
    "website/vi/",
    "docs/vi/",
    "i18n/",
    "locales/",
    "goat/camp/",
    "literature/archive/",
    "goat/literature/archive/",
)
_MAX_LINES_PER_FILE = 5


def _list_repo_files() -> list[str]:
    env = {
        **os.environ,
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_OPTIONAL_LOCKS": "0",
    }
    proc = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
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
    if proc.returncode != 0:
        detail = proc.stderr.strip() or f"exit {proc.returncode}"
        raise RuntimeError(f"git ls-files failed: {detail}")
    return [entry.replace("\\", "/") for entry in proc.stdout.split("\0") if entry]


def _should_scan(rel: str) -> bool:
    if rel.startswith(_SKIP_PREFIXES):
        return False
    return Path(rel).suffix.lower() in _SCAN_SUFFIXES


def main() -> int:
    try:
        repo_files = _list_repo_files()
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
        print(f"no_emoji_ascii: {exc}", file=sys.stderr)
        return 2

    findings: list[str] = []
    for rel in sorted(repo_files):
        if not _should_scan(rel):
            continue
        path = ROOT / rel
        if not path.is_file():
            continue
        try:
            raw = path.read_bytes()
        except OSError as exc:
            print(f"no_emoji_ascii: cannot read {rel}: {exc}", file=sys.stderr)
            return 2
        if all(byte <= 127 for byte in raw):
            continue
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            findings.append(f"{rel}:1: non-ascii non-utf8 bytes")
            continue
        reported = 0
        for line_no, line in enumerate(text.splitlines(), start=1):
            for ch in line:
                if ord(ch) > 127:
                    findings.append(f"{rel}:{line_no}: non-ascii character U+{ord(ch):04X}")
                    reported += 1
                    break
            if reported >= _MAX_LINES_PER_FILE:
                break

    if findings:
        for item in findings:
            print(item, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
