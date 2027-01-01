"""Pack check: block emojis and decorative icons while allowing UTF-8 localized text."""

import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_EXTENSIONS = frozenset({".md", ".py"})
_SKIP_PARTS = frozenset({".git", ".venv", "venv", "__pycache__", "node_modules", "build", "dist"})
_SKIP_PREFIXES = ("goat/camp/", "literature/archive/", "goat/literature/archive/")
ICON_PATTERN = re.compile(r"[\u231a-\u231b\u23e9-\u23fa\u2600-\u27bf\ufe0f\U0001f000-\U0001faff]")


def _list_candidate_paths() -> list[str]:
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
    if proc.returncode == 0:
        return sorted({entry.replace("\\", "/") for entry in proc.stdout.split("\0") if entry})
    paths: list[str] = []
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(ROOT).as_posix()
        parts = rel.split("/")
        if any(part in _SKIP_PARTS for part in parts[:-1]):
            continue
        paths.append(rel)
    return paths


def main() -> int:
    try:
        candidates = _list_candidate_paths()
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"[ERR] no_emoji: {exc}", file=sys.stderr)
        return 2

    findings: list[str] = []
    for rel in candidates:
        if any(rel.startswith(prefix) for prefix in _SKIP_PREFIXES):
            continue
        path = ROOT / rel
        if not path.is_file() or path.suffix.lower() not in _EXTENSIONS:
            continue
        try:
            text = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError) as exc:
            print(f"[ERR] no_emoji: cannot read {rel}: {exc}", file=sys.stderr)
            return 2
        for line_no, line in enumerate(text.splitlines(), start=1):
            if ICON_PATTERN.search(line):
                findings.append(f"{rel}:{line_no}: decorative icon or emoji not allowed")

    if findings:
        for item in findings:
            print(item, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
