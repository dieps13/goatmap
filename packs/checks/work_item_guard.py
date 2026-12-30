"""Pack check: require a goat/tracks/ entry or matching active track for larger code edits."""

import fnmatch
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
    r"^\s*(?:-\s*)?(?:\*\*)?([A-Za-z][A-Za-z0-9-]*)(?:\*\*)?:\s*(.*?)\s*$"
)
_BOLD_HEADER_RE = re.compile(
    r"^\s*(?:-\s*)?\*\*([A-Za-z][A-Za-z0-9-]*):\*\*\s*(.*?)\s*$"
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


def _commit_exists(commit_ref: str) -> bool:
    cleaned = commit_ref.strip()
    if _COMMIT_SHA_RE.match(cleaned) is None:
        return False
    proc = _run_git(["cat-file", "-e", f"{cleaned}^{{commit}}"])
    return proc.returncode == 0


def _commit_is_ancestor(commit_ref: str) -> bool:
    cleaned = commit_ref.strip()
    if _COMMIT_SHA_RE.match(cleaned) is None:
        return False
    proc = _run_git(["merge-base", "--is-ancestor", cleaned, "HEAD"])
    return proc.returncode == 0


def _is_shallow_repo() -> bool:
    proc = _run_git(["rev-parse", "--is-shallow-repository"])
    return proc.returncode == 0 and proc.stdout.strip().lower() == "true"


def _is_path_tracked_clean(rel_path: str) -> bool:
    norm = rel_path.replace("\\", "/").strip()
    if not norm or norm.startswith("-"):
        return False
    committed = _run_git(["cat-file", "-e", f"HEAD:{norm}"])
    if committed.returncode != 0:
        return False
    clean = _run_git(["diff", "--quiet", "HEAD", "--", norm])
    return clean.returncode == 0


def _commit_satisfies_policy(
    commit_ref: str,
    *,
    is_shallow: bool,
    commit_check: str,
    receipt_rel_path: str,
) -> bool:
    cleaned = commit_ref.strip()
    if _COMMIT_SHA_RE.match(cleaned) is None:
        return False
    if commit_check == "tracked":
        return (
            not is_shallow and _commit_exists(cleaned) and _commit_is_ancestor(cleaned)
        ) or _is_path_tracked_clean(receipt_rel_path)
    if is_shallow:
        return _commit_exists(cleaned) or _is_path_tracked_clean(receipt_rel_path)
    return _commit_exists(cleaned) and _commit_is_ancestor(cleaned)


def _load_repo_settings(root: Path) -> tuple[frozenset[str], str]:
    config_path = root / "goat" / "config.toml"
    if not config_path.is_file():
        return frozenset({"lab"}), "ancestor"
    parsed = tomllib.loads(config_path.read_text(encoding="utf-8-sig"))
    tracks = parsed.get("tracks")
    if isinstance(tracks, dict) and "lab_tracks" in tracks:
        raw_lab = tracks["lab_tracks"]
        lab_tracks = (
            frozenset(str(name) for name in raw_lab)
            if isinstance(raw_lab, list)
            else frozenset()
        )
    else:
        capabilities = parsed.get("capabilities")
        if isinstance(capabilities, dict):
            lab_tracks = (
                frozenset({"lab"}) if bool(capabilities.get("briefs", False)) else frozenset()
            )
        else:
            lab_tracks = frozenset()

    commit_check = "ancestor"
    git_cfg = parsed.get("git")
    if isinstance(git_cfg, dict) and "commit_check" in git_cfg:
        raw_policy = git_cfg["commit_check"]
        if raw_policy in ("ancestor", "tracked"):
            commit_check = str(raw_policy)
        else:
            raise ValueError(f"Invalid git.commit_check: {raw_policy!r}")
    return lab_tracks, commit_check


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


def _parse_owns(raw: str) -> tuple[str, ...]:
    cleaned = raw.strip().strip("`")
    if cleaned.lower() in _EMPTY_COMMIT_MARKERS:
        return ()
    owns: list[str] = []
    for part in cleaned.split(","):
        token = part.strip().strip("`")
        if token.lower() in _EMPTY_COMMIT_MARKERS:
            continue
        norm = token.replace("\\", "/")
        while norm.startswith("./"):
            norm = norm[2:]
        norm = norm.rstrip("/")
        if not norm:
            norm = "."
        while norm.endswith("/**") or norm.endswith("/*"):
            norm = norm.rsplit("/", 1)[0]
        if norm in {"*", "**"}:
            norm = "."
        if norm not in owns:
            owns.append(norm)
    return tuple(owns)


def _glob_variants(pattern: str) -> tuple[str, ...]:
    variants = [pattern]
    idx = 0
    while idx < len(variants):
        cur = variants[idx]
        idx += 1
        if cur.startswith("**/"):
            trimmed = cur[3:]
            if trimmed and trimmed not in variants:
                variants.append(trimmed)
        pos = cur.find("/**/")
        while pos != -1:
            collapsed = f"{cur[:pos]}/{cur[pos + 4 :]}"
            if collapsed not in variants:
                variants.append(collapsed)
            pos = cur.find("/**/", pos + 1)
    return tuple(variants)


def _owns_matches_path(pattern: str, rel_path: str) -> bool:
    pat = pattern.lower()
    target = rel_path.lower()
    if any(ch in pat for ch in "*?["):
        return any(fnmatch.fnmatchcase(target, variant) for variant in _glob_variants(pat))
    return pat == "." or target == pat or target.startswith(f"{pat}/")


def _collect_touched_track_owns(
    tracks_root: Path,
    changed: set[str],
) -> list[tuple[str, tuple[str, ...]]]:
    touched_keys: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for rel in sorted(changed):
        if not rel.startswith(_TRACKS_PREFIX):
            continue
        parts = rel.split("/")
        if len(parts) < 4:
            continue
        pair = (parts[2], parts[3])
        if pair not in seen:
            seen.add(pair)
            touched_keys.append(pair)

    items: list[tuple[str, tuple[str, ...]]] = []
    for track_name, item_id in touched_keys:
        item_dir = tracks_root / track_name / item_id
        if not item_dir.is_dir():
            continue
        doc_path = next(
            (
                item_dir / name
                for name in ("plan.md", "issue.md", "topic.md")
                if (item_dir / name).is_file()
            ),
            None,
        )
        if doc_path is None:
            continue
        headers = _parse_headers(doc_path.read_text(encoding="utf-8-sig"))
        items.append((f"{track_name}/{item_id}", _parse_owns(headers.get("owns", ""))))
    return items


def _collect_open_tracks(
    tracks_root: Path,
    lab_tracks: frozenset[str],
    *,
    is_shallow: bool,
    commit_check: str,
) -> list[tuple[str, tuple[str, ...]]]:
    if not tracks_root.is_dir():
        return []
    open_tracks: list[tuple[str, tuple[str, ...]]] = []
    for track_dir in sorted(tracks_root.iterdir()):
        if not track_dir.is_dir():
            continue
        is_lab = track_dir.name in lab_tracks
        for item_dir in sorted(track_dir.iterdir()):
            if not item_dir.is_dir():
                continue
            item_key = f"{track_dir.name}/{item_dir.name}"
            plan_path = item_dir / "plan.md"
            if plan_path.is_file():
                plan_headers = _parse_headers(plan_path.read_text(encoding="utf-8-sig"))
                owns = _parse_owns(plan_headers.get("owns", ""))
                runs_dir = item_dir / "runs"
                runs = sorted(runs_dir.glob("*.md")) if runs_dir.is_dir() else []
                if not runs:
                    open_tracks.append((item_key, owns))
                    continue
                latest_run = runs[-1]
                receipt_rel = latest_run.relative_to(ROOT).as_posix()
                headers = _parse_headers(latest_run.read_text(encoding="utf-8-sig"))
                outcome = headers.get("outcome", "").strip().lower()
                result = headers.get("result", "").strip().lower()
                commit = headers.get("commit", "").strip()
                lab_outcome = outcome or (result if result in _VALID_LAB_OUTCOMES else "")
                if is_lab and lab_outcome:
                    if lab_outcome not in {"confirmed", "disproved"}:
                        open_tracks.append((item_key, owns))
                        continue
                    if commit.lower() in _EMPTY_COMMIT_MARKERS:
                        continue
                    if commit.lower() in {"pending", "tbd"} or not _commit_satisfies_policy(
                        commit,
                        is_shallow=is_shallow,
                        commit_check=commit_check,
                        receipt_rel_path=receipt_rel,
                    ):
                        open_tracks.append((item_key, owns))
                    continue
                if result != "pass":
                    open_tracks.append((item_key, owns))
                    continue
                if commit.lower() in _OPEN_COMMIT_MARKERS or not _commit_satisfies_policy(
                    commit,
                    is_shallow=is_shallow,
                    commit_check=commit_check,
                    receipt_rel_path=receipt_rel,
                ):
                    open_tracks.append((item_key, owns))
                continue
            issue_path = item_dir / "issue.md"
            topic_path = item_dir / "topic.md"
            if issue_path.is_file() or topic_path.is_file():
                doc_path = issue_path if issue_path.is_file() else topic_path
                doc_headers = _parse_headers(doc_path.read_text(encoding="utf-8-sig"))
                owns = _parse_owns(doc_headers.get("owns", ""))
                steps_dir = item_dir / "steps"
                steps = sorted(steps_dir.glob("*.md")) if steps_dir.is_dir() else []
                if not steps:
                    open_tracks.append((item_key, owns))
                    continue
                latest_step = steps[-1]
                step_rel = latest_step.relative_to(ROOT).as_posix()
                headers = _parse_headers(latest_step.read_text(encoding="utf-8-sig"))
                step_type = headers.get("type", "").strip().lower()
                commit = headers.get("commit", "").strip()
                if step_type not in _TERMINAL_STEP_TYPES:
                    open_tracks.append((item_key, owns))
                    continue
                if commit.lower() in {"pending", "tbd"}:
                    open_tracks.append((item_key, owns))
                    continue
                if commit.lower() not in _EMPTY_COMMIT_MARKERS and not _commit_satisfies_policy(
                    commit,
                    is_shallow=is_shallow,
                    commit_check=commit_check,
                    receipt_rel_path=step_rel,
                ):
                    open_tracks.append((item_key, owns))
    return open_tracks


def _collect_changed_paths() -> set[str] | None:
    inside = _run_git(["rev-parse", "--is-inside-work-tree"])
    if inside.returncode != 0 or inside.stdout.strip().lower() != "true":
        return None
    head = _run_git(["rev-parse", "--verify", "--quiet", "HEAD"])
    if head.returncode != 0:
        return None

    base_ref = os.environ.get("GOAT_BASE_REF", "").strip()
    diff_target = "HEAD"
    if base_ref:
        if base_ref.startswith("-") or any(ord(ch) < 32 or ord(ch) == 127 for ch in base_ref):
            raise RuntimeError(f"Invalid GOAT_BASE_REF: '{base_ref}'")
        verify_proc = _run_git(["rev-parse", "--verify", "--quiet", f"{base_ref}^{{commit}}"])
        if verify_proc.returncode != 0:
            raise RuntimeError(f"GOAT_BASE_REF commit not found: '{base_ref}'")
        mb_proc = _run_git(["merge-base", base_ref, "HEAD"])
        mb_sha = mb_proc.stdout.strip()
        diff_target = mb_sha if (mb_proc.returncode == 0 and mb_sha) else base_ref

    diff_proc = _run_git(["diff", "--name-only", "-z", diff_target, "--"])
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
    has_track_edit = any(path.startswith(_TRACKS_PREFIX) for path in changed)
    try:
        lab_tracks, commit_check = _load_repo_settings(ROOT)
        is_shallow = _is_shallow_repo()
        tracks_root = ROOT / "goat" / "tracks"
        open_tracks = _collect_open_tracks(
            tracks_root,
            lab_tracks,
            is_shallow=is_shallow,
            commit_check=commit_check,
        )
        touched_tracks = _collect_touched_track_owns(tracks_root, changed)
    except (
        OSError,
        RuntimeError,
        UnicodeError,
        ValueError,
        subprocess.TimeoutExpired,
        tomllib.TOMLDecodeError,
    ) as exc:
        print(f"[ERR] work-item-guard: {exc}", file=sys.stderr)
        return 2

    relevant_by_key: dict[str, tuple[str, ...]] = {}
    for key, owns in (*open_tracks, *touched_tracks):
        relevant_by_key.setdefault(key, owns)
    relevant_tracks = list(relevant_by_key.items())

    if not relevant_tracks:
        if has_track_edit:
            return 0
        sample = ", ".join(code_paths[:4])
        print(
            f"[FAIL] work-item-guard: {len(code_paths)} changed/untracked files under "
            f"src/ or skills/ ({sample}) with no goat/tracks/ update or active open track",
            file=sys.stderr,
        )
        return 1

    # Preserve backwards compatibility when any open or touched track omits Owns:.
    if any(not owns for _key, owns in relevant_tracks):
        return 0

    all_owns = tuple(pat for _key, owns in relevant_tracks for pat in owns)
    uncovered = [
        path
        for path in code_paths
        if not any(_owns_matches_path(pat, path) for pat in all_owns)
    ]
    if not uncovered:
        return 0

    sample = ", ".join(uncovered[:4])
    print(
        f"[FAIL] work-item-guard: {len(uncovered)} changed/untracked files under "
        f"src/ or skills/ ({sample}) are outside active tracks' Owns paths",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
