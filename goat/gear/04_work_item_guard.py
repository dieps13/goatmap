"""Pack check: require a goat/tracks/ entry or active track for larger code edits."""

import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_CODE_PREFIXES = ("src/", "skills/")
_TRACKS_PREFIX = "goat/tracks/"
_MAX_UNTRACKED_CODE_FILES = 2
_OPEN_COMMIT_MARKERS = frozenset({"", "-", "none", "pending", "tbd"})
_EMPTY_COMMIT_MARKERS = frozenset({"", "-", "none"})
_VALID_LAB_OUTCOMES = frozenset({"confirmed", "disproved", "inconclusive"})
_TERMINAL_STEP_TYPES = frozenset({"verified", "wontfix", "complete"})
_COMMIT_SHA_RE = re.compile(r"^[0-9a-fA-F]{7,40}$")
_HEADER_RE = re.compile(
    r"^\s*(?:-\s*)?(?:\*\*)?([A-Za-z][A-Za-z0-9-]*)(?:\*\*)?:\s*(?:\*\*)?\s*(.*?)\s*$"
)
_BOLD_HEADER_RE = re.compile(
    r"^\s*(?:-\s*)?\*\*([A-Za-z][A-Za-z0-9-]*):\*\*\s*(.*?)\s*$"
)


def _run_git(args: list[str]) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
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


def _commit_exists(commit_ref: str) -> bool:
    cleaned = commit_ref.strip()
    if _COMMIT_SHA_RE.match(cleaned) is None:
        return False
    proc = _run_git(["cat-file", "-e", f"{cleaned}^{{commit}}"])
    return proc.returncode == 0


def _load_lab_tracks(root: Path) -> frozenset[str]:
    config_path = root / "goat" / "config.toml"
    if not config_path.is_file():
        return frozenset({"lab"})
    parsed = tomllib.loads(config_path.read_text(encoding="utf-8-sig"))
    tracks = parsed.get("tracks")
    if isinstance(tracks, dict) and "lab_tracks" in tracks:
        raw_lab = tracks["lab_tracks"]
        if isinstance(raw_lab, list):
            return frozenset(str(name) for name in raw_lab)
        return frozenset()
    capabilities = parsed.get("capabilities")
    if isinstance(capabilities, dict):
        return frozenset({"lab"}) if bool(capabilities.get("briefs", False)) else frozenset()
    return frozenset()


def _parse_headers(text: str) -> dict[str, str]:
    headers: dict[str, str] = {}
    for line in text.splitlines():
        if line.lstrip().startswith("#"):
            continue
        match = _BOLD_HEADER_RE.match(line) or _HEADER_RE.match(line)
        if match is None:
            continue
        key = match.group(1).strip().lower()
        value = match.group(2).strip().strip("`")
        if key not in headers:
            headers[key] = value
    return headers


def _has_active_open_track(tracks_root: Path, lab_tracks: frozenset[str]) -> bool:
    if not tracks_root.is_dir():
        return False
    for track_dir in sorted(tracks_root.iterdir()):
        if not track_dir.is_dir():
            continue
        is_lab = track_dir.name in lab_tracks
        for item_dir in sorted(track_dir.iterdir()):
            if not item_dir.is_dir():
                continue
            plan_path = item_dir / "plan.md"
            if plan_path.is_file():
                runs_dir = item_dir / "runs"
                runs = sorted(runs_dir.glob("*.md")) if runs_dir.is_dir() else []
                if not runs:
                    return True
                headers = _parse_headers(runs[-1].read_text(encoding="utf-8-sig"))
                outcome = headers.get("outcome", "").strip().lower()
                result = headers.get("result", "").strip().lower()
                commit = headers.get("commit", "").strip()
                lab_outcome = outcome or (result if result in _VALID_LAB_OUTCOMES else "")
                if is_lab and lab_outcome:
                    if lab_outcome not in {"confirmed", "disproved"}:
                        return True
                    if commit.lower() in _EMPTY_COMMIT_MARKERS:
                        continue
                    if commit.lower() in {"pending", "tbd"} or not _commit_exists(commit):
                        return True
                    continue
                if result != "pass":
                    return True
                if commit.lower() in _OPEN_COMMIT_MARKERS or not _commit_exists(commit):
                    return True
                continue
            issue_path = item_dir / "issue.md"
            topic_path = item_dir / "topic.md"
            if issue_path.is_file() or topic_path.is_file():
                steps_dir = item_dir / "steps"
                steps = sorted(steps_dir.glob("*.md")) if steps_dir.is_dir() else []
                if not steps:
                    return True
                headers = _parse_headers(steps[-1].read_text(encoding="utf-8-sig"))
                step_type = headers.get("type", "").strip().lower()
                commit = headers.get("commit", "").strip()
                if step_type not in _TERMINAL_STEP_TYPES:
                    return True
                if commit.lower() in {"pending", "tbd"}:
                    return True
                if commit.lower() not in _EMPTY_COMMIT_MARKERS and not _commit_exists(commit):
                    return True
    return False


def _collect_changed_paths() -> set[str] | None:
    inside = _run_git(["rev-parse", "--is-inside-work-tree"])
    if inside.returncode != 0 or inside.stdout.strip().lower() != "true":
        return None
    head = _run_git(["rev-parse", "--verify", "--quiet", "HEAD"])
    if head.returncode != 0:
        return None

    diff_proc = _run_git(["diff", "--name-only", "-z", "HEAD", "--"])
    if diff_proc.returncode != 0:
        detail = diff_proc.stderr.strip() or f"exit {diff_proc.returncode}"
        raise RuntimeError(f"git diff failed: {detail}")
    untracked_proc = _run_git(["ls-files", "-z", "--others", "--exclude-standard"])
    if untracked_proc.returncode != 0:
        detail = untracked_proc.stderr.strip() or f"exit {untracked_proc.returncode}"
        raise RuntimeError(f"git ls-files failed: {detail}")

    changed: set[str] = set()
    for raw in (*diff_proc.stdout.split("\0"), *untracked_proc.stdout.split("\0")):
        if raw:
            changed.add(raw.replace("\\", "/"))
    return changed


def main() -> int:
    try:
        changed = _collect_changed_paths()
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
        print(f"[ERR] work-item-guard: {exc}", file=sys.stderr)
        return 2

    if changed is None:
        return 0

    code_paths = sorted(path for path in changed if path.startswith(_CODE_PREFIXES))
    if len(code_paths) <= _MAX_UNTRACKED_CODE_FILES:
        return 0
    if any(path.startswith(_TRACKS_PREFIX) for path in changed):
        return 0
    try:
        lab_tracks = _load_lab_tracks(ROOT)
        if _has_active_open_track(ROOT / "goat" / "tracks", lab_tracks):
            return 0
    except (
        OSError,
        RuntimeError,
        UnicodeError,
        subprocess.TimeoutExpired,
        tomllib.TOMLDecodeError,
    ) as exc:
        print(f"[ERR] work-item-guard: {exc}", file=sys.stderr)
        return 2

    sample = ", ".join(code_paths[:4])
    print(
        f"[FAIL] work-item-guard: {len(code_paths)} changed/untracked files under "
        f"src/ or skills/ ({sample}) with no goat/tracks/ update or active open track",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
