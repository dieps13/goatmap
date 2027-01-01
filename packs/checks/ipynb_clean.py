"""Pack check: fail if any tracked or non-ignored .ipynb retains cell outputs."""

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _list_notebooks() -> list[str]:
    env = {
        **os.environ,
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_OPTIONAL_LOCKS": "0",
    }
    proc = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", "*.ipynb"],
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


def main() -> int:
    try:
        notebooks = _list_notebooks()
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
        print(f"ipynb_clean: {exc}", file=sys.stderr)
        return 2

    offenders: list[str] = []
    for rel in sorted(notebooks):
        path = ROOT / rel
        if not path.is_file():
            continue
        try:
            payload: object = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            print(f"ipynb_clean: invalid notebook JSON in {rel}: {exc}", file=sys.stderr)
            return 2
        if not isinstance(payload, dict):
            print(f"ipynb_clean: expected JSON object in {rel}", file=sys.stderr)
            return 2
        raw_cells: object = payload.get("cells", [])
        if not isinstance(raw_cells, list):
            print(f"ipynb_clean: expected cells list in {rel}", file=sys.stderr)
            return 2
        for idx, cell in enumerate(raw_cells, start=1):
            if not isinstance(cell, dict) or cell.get("cell_type") != "code":
                continue
            outputs: object = cell.get("outputs")
            exec_count: object = cell.get("execution_count")
            has_outputs = isinstance(outputs, list) and len(outputs) > 0
            if has_outputs or exec_count is not None:
                offenders.append(f"{rel}:cell {idx}: notebook has unstripped output")

    if offenders:
        for line in offenders:
            print(line, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
