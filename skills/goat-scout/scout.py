"""Zero-dependency brownfield repository scout and offline animated goat tour renderer."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import tomllib
import webbrowser
from collections import Counter, deque
from pathlib import Path, PurePosixPath
from typing import Any

_EXTERNAL_SCHEMES = ("http://", "https://", "mailto:", "tel:", "data:")
_SKIP_WALK_DIRS = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        ".venv",
        "venv",
        "node_modules",
        "__pycache__",
        ".pytest_cache",
        ".ruff_cache",
        "dist",
        "build",
    }
)
_GROUP_SUBDIR_ROOTS = frozenset(
    {
        "src",
        "tests",
        "test",
        "packs",
        "skills",
        "packages",
        "apps",
        "services",
        "cmd",
        "internal",
        "pkg",
        "lib",
        "app",
        "web",
    }
)
_CODE_EXTS = frozenset(
    {
        ".py",
        ".ts",
        ".tsx",
        ".js",
        ".jsx",
        ".mjs",
        ".cjs",
        ".go",
        ".rs",
        ".java",
        ".cs",
    }
)
_JS_TS_EXTS = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs")
_ENTRY_NAMES = frozenset(
    {"cli", "main", "__main__", "index", "app", "server", "manage", "wsgi", "asgi", "run"}
)
_CONFIG_FILENAMES = frozenset(
    {
        "pyproject.toml",
        "package.json",
        "go.mod",
        "Cargo.toml",
        "tsconfig.json",
        "tach.toml",
        "goat/config.toml",
    }
)
_INFRA_FILENAMES = frozenset(
    {"Dockerfile", "docker-compose.yml", "docker-compose.yaml", "compose.yml", "Makefile"}
)
_LAYER_ORDER = (
    "entry",
    "api",
    "service",
    "core",
    "data",
    "config",
    "docs",
    "infra",
    "test",
)
_LAYER_PATTERNS: tuple[tuple[str, frozenset[str]], ...] = (
    ("test", frozenset({"test", "tests", "__tests__", "spec", "specs"})),
    ("api", frozenset({"api", "routes", "router", "controllers", "handlers", "endpoints"})),
    ("entry", frozenset({"cli", "cmd", "bin"})),
    ("service", frozenset({"services", "service", "gates", "domain", "logic", "workflows"})),
    ("data", frozenset({"models", "db", "data", "assets", "migrations", "schema", "repository"})),
    ("core", frozenset({"core", "lib", "utils", "helpers", "common", "shared", "internal", "pkg"})),
    ("config", frozenset({"config", "settings", "constants"})),
    ("docs", frozenset({"docs", "documentation"})),
    ("infra", frozenset({"infra", "deploy", "docker", ".github", ".githooks", "k8s"})),
)
_MAX_MODULE_NODES = 36
_MAX_NON_CODE_NODES = 6

_JS_IMPORT_RE = re.compile(
    r"""(?:import|export)\s+(?:type\s+)?(?:[\s\S]*?\s+from\s+)?["']([^"']+)["']"""
    r"""|require\(\s*["']([^"']+)["']\s*\)"""
)
_GO_IMPORT_SINGLE_RE = re.compile(r'import\s+(?:[A-Za-z0-9_.]+\s+)?"([^"]+)"')
_GO_IMPORT_BLOCK_RE = re.compile(r"import\s*\(([\s\S]*?)\)")
_GO_QUOTED_RE = re.compile(r'"([^"]+)"')
_RS_USE_RE = re.compile(r"\buse\s+crate::([A-Za-z0-9_]+)")
_RS_MOD_RE = re.compile(r"^\s*(?:pub\s+)?mod\s+([A-Za-z0-9_]+)\s*;", re.MULTILINE)
_JAVA_IMPORT_RE = re.compile(r"^\s*import\s+(?:static\s+)?([A-Za-z0-9_.]+)\s*;", re.MULTILINE)
_CS_USING_RE = re.compile(r"^\s*using\s+([A-Za-z0-9_.]+)\s*;", re.MULTILINE)
_FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
_MD_LINK_RE = re.compile(r"(?<!!)\[[^\]]*\]\(([^)]+)\)")
_INLINE_CODE_RE = re.compile(r"`[^`]*`")
_LINK_TITLE_RE = re.compile(r"""\s+(?:"[^"]*"|'[^']*')\s*$""")


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8", errors="replace")


def strip_jsonc(text: str) -> str:
    """Strip // and /* */ comments and trailing commas while preserving string literals."""
    out: list[str] = []
    i = 0
    n = len(text)
    in_str = False
    escaped = False

    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if in_str:
            out.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_str = False
            i += 1
            continue
        if ch == '"':
            in_str = True
            out.append(ch)
            i += 1
            continue
        if ch == "/" and nxt == "/":
            i += 2
            while i < n and text[i] != "\n":
                i += 1
            continue
        if ch == "/" and nxt == "*":
            i += 2
            while i + 1 < n and not (text[i] == "*" and text[i + 1] == "/"):
                if text[i] == "\n":
                    out.append("\n")
                i += 1
            i += 2
            continue
        out.append(ch)
        i += 1

    cleaned = "".join(out)
    final: list[str] = []
    in_str = False
    escaped = False
    m = len(cleaned)
    for idx, ch in enumerate(cleaned):
        if in_str:
            final.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
            final.append(ch)
            continue
        if ch == ",":
            look = idx + 1
            while look < m and cleaned[look] in " \t\r\n":
                look += 1
            if look < m and cleaned[look] in "}]":
                continue
        final.append(ch)
    return "".join(final)


def _strip_code_comments(text: str) -> str:
    """Strip // and /* */ comments while preserving string literals."""
    out: list[str] = []
    i = 0
    n = len(text)
    quote: str | None = None
    escaped = False
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if quote is not None:
            out.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == quote:
                quote = None
            i += 1
            continue
        if ch in {'"', "'", "`"}:
            quote = ch
            out.append(ch)
            i += 1
            continue
        if ch == "/" and nxt == "/":
            i += 2
            while i < n and text[i] != "\n":
                i += 1
            continue
        if ch == "/" and nxt == "*":
            i += 2
            while i + 1 < n and not (text[i] == "*" and text[i + 1] == "/"):
                if text[i] == "\n":
                    out.append("\n")
                i += 1
            i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _run_git_bytes(repo_root: Path, args: list[str], *, timeout: float = 15.0) -> bytes | None:
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    try:
        proc = subprocess.run(
            ["git", *args],
            cwd=repo_root,
            env=env,
            shell=False,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout


def _has_symlink_component(repo_root: Path, rel_path: str) -> bool:
    cur = repo_root
    for part in PurePosixPath(rel_path).parts:
        cur = cur / part
        if cur.is_symlink():
            return True
    return False


def _read_text_safe(repo_root: Path, rel_path: str, *, max_bytes: int = 512_000) -> str | None:
    if _has_symlink_component(repo_root, rel_path):
        return None
    target = repo_root / rel_path
    try:
        stat = os.lstat(target)
    except OSError:
        return None
    if stat.st_size > max_bytes or not target.is_file():
        return None
    try:
        raw = target.read_bytes()
    except OSError:
        return None
    if b"\x00" in raw[:4096]:
        return None
    return raw.decode("utf-8-sig", errors="replace")


def list_project_files(repo_root: Path) -> tuple[list[str], bool]:
    """Return (sorted_posix_paths, is_git_repo) skipping symlinks and ignored files."""
    is_git_raw = _run_git_bytes(repo_root, ["rev-parse", "--is-inside-work-tree"])
    is_git = is_git_raw is not None and is_git_raw.strip().lower() == b"true"

    if is_git:
        raw = _run_git_bytes(
            repo_root, ["ls-files", "-z", "--cached", "--others", "--exclude-standard"]
        )
        if raw is not None:
            seen: set[str] = set()
            for entry in raw.split(b"\x00"):
                if not entry:
                    continue
                rel = entry.decode("utf-8", errors="replace").replace("\\", "/")
                if rel in seen or _has_symlink_component(repo_root, rel):
                    continue
                target = repo_root / rel
                if target.is_file():
                    seen.add(rel)
            return sorted(seen), True

    found: list[str] = []
    for dirpath, dirnames, filenames in os.walk(repo_root, followlinks=False):
        dirnames[:] = sorted(
            d for d in dirnames if d not in _SKIP_WALK_DIRS and not (Path(dirpath) / d).is_symlink()
        )
        base = Path(dirpath)
        for name in sorted(filenames):
            candidate = base / name
            if candidate.is_symlink() or not candidate.is_file():
                continue
            rel = candidate.relative_to(repo_root).as_posix()
            found.append(rel)
    return sorted(found), is_git


def _get_git_head(repo_root: Path, is_git: bool) -> str | None:
    if not is_git:
        return None
    raw = _run_git_bytes(repo_root, ["rev-parse", "--verify", "--quiet", "HEAD"])
    if not raw:
        return None
    sha = raw.decode("utf-8", errors="replace").strip()
    return sha[:7] if sha else None


def _get_git_dirty_files(repo_root: Path, is_git: bool) -> list[str]:
    if not is_git:
        return []
    raw = _run_git_bytes(repo_root, ["status", "--porcelain=v1", "-z"])
    if not raw:
        return []
    tokens = [tok.decode("utf-8", errors="replace") for tok in raw.split(b"\x00") if tok]
    changed: list[str] = []
    idx = 0
    while idx < len(tokens):
        entry = tokens[idx]
        idx += 1
        if len(entry) >= 4:
            status = entry[:2]
            path = entry[3:].replace("\\", "/")
            changed.append(path)
            if ("R" in status or "C" in status) and idx < len(tokens):
                idx += 1
    return sorted(set(changed))


def _get_git_churn(repo_root: Path, is_git: bool) -> dict[str, int]:
    if not is_git:
        return {}
    raw = _run_git_bytes(repo_root, ["log", "-n", "100", "--name-only", "--pretty=format:"])
    if not raw:
        return {}
    counts: Counter[str] = Counter()
    for line in raw.decode("utf-8", errors="replace").splitlines():
        cleaned = line.strip().replace("\\", "/")
        if cleaned:
            counts[cleaned] += 1
    return dict(counts)


def load_resolver_configs(repo_root: Path, rel_files: list[str]) -> dict[str, Any]:
    """Load lightweight toolchain, alias, and workspace hints from standard manifests."""
    ts_aliases: dict[str, tuple[str, list[str]]] = {}
    workspaces: dict[str, str] = {}
    go_modules: list[tuple[str, str]] = []
    scripts: dict[str, str] = {}
    python_tools: list[str] = []
    project_name = repo_root.name

    for rel in rel_files:
        name = PurePosixPath(rel).name
        parent = PurePosixPath(rel).parent.as_posix()
        base_dir = "" if parent == "." else parent

        if name == "tsconfig.json":
            text = _read_text_safe(repo_root, rel)
            if text is None:
                continue
            try:
                data = json.loads(strip_jsonc(text))
            except json.JSONDecodeError:
                continue
            if not isinstance(data, dict):
                continue
            opts = data.get("compilerOptions", {})
            if not isinstance(opts, dict):
                continue
            raw_base = opts.get("baseUrl", ".")
            norm_base = PurePosixPath(base_dir or ".", str(raw_base)).as_posix()
            norm_base = "" if norm_base == "." else norm_base.strip("/")
            raw_paths = opts.get("paths", {})
            if isinstance(raw_paths, dict):
                for alias, targets in raw_paths.items():
                    if isinstance(alias, str) and isinstance(targets, list):
                        clean_targets = [str(t) for t in targets if isinstance(t, str)]
                        if clean_targets:
                            ts_aliases[alias] = (norm_base, clean_targets)

        elif name == "package.json":
            text = _read_text_safe(repo_root, rel)
            if text is None:
                continue
            try:
                data = json.loads(text)
            except json.JSONDecodeError:
                continue
            if not isinstance(data, dict):
                continue
            pkg_name = data.get("name")
            if isinstance(pkg_name, str) and pkg_name:
                if base_dir == "":
                    project_name = pkg_name
                else:
                    workspaces[pkg_name] = base_dir
            if base_dir == "" and isinstance(data.get("scripts"), dict):
                for k, v in data["scripts"].items():
                    if isinstance(k, str) and isinstance(v, str):
                        scripts[k] = v

        elif name == "go.mod":
            text = _read_text_safe(repo_root, rel)
            if text is None:
                continue
            for line in text.splitlines():
                stripped = line.split("//", 1)[0].strip()
                if stripped.startswith("module "):
                    prefix = stripped[7:].strip()
                    if prefix:
                        go_modules.append((base_dir, prefix))
                    break

        elif rel == "pyproject.toml":
            text = _read_text_safe(repo_root, rel)
            if text is None:
                continue
            try:
                data = tomllib.loads(text)
            except tomllib.TOMLDecodeError:
                continue
            proj = data.get("project", {})
            if isinstance(proj, dict) and isinstance(proj.get("name"), str):
                project_name = proj["name"]
            blob = text.lower()
            for tool in ("ruff", "pyright", "pytest", "tach", "mypy", "flake8"):
                if tool in blob:
                    python_tools.append(tool)

    go_modules.sort(key=lambda item: len(item[1]), reverse=True)
    return {
        "projectName": project_name,
        "tsAliases": ts_aliases,
        "workspaces": workspaces,
        "goModules": go_modules,
        "scripts": scripts,
        "pythonTools": sorted(set(python_tools)),
    }


def _resolve_with_exts(
    candidate_base: str, all_files_set: set[str], exts: tuple[str, ...]
) -> str | None:
    norm = candidate_base.strip("/")
    if not norm:
        return None
    if norm in all_files_set:
        return norm
    for ext in exts:
        p = f"{norm}{ext}"
        if p in all_files_set:
            return p
    for ext in exts:
        p = f"{norm}/index{ext}"
        if p in all_files_set:
            return p
    return None


def _resolve_python_target(
    rel_path: str,
    module_name: str | None,
    level: int,
    imported_names: list[str],
    all_files_set: set[str],
) -> list[str]:
    parent_parts = list(PurePosixPath(rel_path).parent.parts)
    if parent_parts == ["."]:
        parent_parts = []
    targets: list[str] = []

    search_roots: list[str] = []
    if level > 0:
        drop = level - 1
        base_parts = parent_parts[:-drop] if drop > 0 else parent_parts
        prefix = "/".join(base_parts)
        rel_mod = (module_name or "").replace(".", "/")
        combined = "/".join(p for p in (prefix, rel_mod) if p)
        search_roots.append(combined)
    else:
        rel_mod = (module_name or "").replace(".", "/")
        if rel_mod:
            search_roots.extend([rel_mod, f"src/{rel_mod}"])

    for root in search_roots:
        for candidate in (f"{root}.py", f"{root}/__init__.py"):
            if candidate in all_files_set and candidate != rel_path:
                targets.append(candidate)
        for name in imported_names:
            if name == "*":
                continue
            sub = f"{root}/{name}"
            for candidate in (f"{sub}.py", f"{sub}/__init__.py"):
                if candidate in all_files_set and candidate != rel_path:
                    targets.append(candidate)
    return sorted(set(targets))


def _resolve_ts_spec(
    rel_path: str,
    spec: str,
    all_files_set: set[str],
    configs: dict[str, Any],
) -> str | None:
    if spec.startswith((".", "/")):
        parent = PurePosixPath(rel_path).parent
        joined = os.path.normpath(os.path.join(str(parent), spec)).replace("\\", "/")
        return _resolve_with_exts(joined.removeprefix("./"), all_files_set, _JS_TS_EXTS)

    ts_aliases: dict[str, tuple[str, list[str]]] = configs.get("tsAliases", {})
    for alias, (base_dir, alias_targets) in ts_aliases.items():
        if alias.endswith("/*") and spec.startswith(alias[:-1]):
            suffix = spec[len(alias) - 1 :]
            for tgt in alias_targets:
                mapped = tgt[:-1] + suffix if tgt.endswith("/*") else tgt
                joined = os.path.normpath(os.path.join(base_dir or ".", mapped)).replace("\\", "/")
                found = _resolve_with_exts(joined.removeprefix("./"), all_files_set, _JS_TS_EXTS)
                if found:
                    return found
        elif spec == alias:
            for tgt in alias_targets:
                joined = os.path.normpath(os.path.join(base_dir or ".", tgt)).replace("\\", "/")
                found = _resolve_with_exts(joined.removeprefix("./"), all_files_set, _JS_TS_EXTS)
                if found:
                    return found

    workspaces: dict[str, str] = configs.get("workspaces", {})
    for pkg_name, pkg_dir in workspaces.items():
        if spec == pkg_name or spec.startswith(f"{pkg_name}/"):
            rest = spec[len(pkg_name) :].lstrip("/")
            base = f"{pkg_dir}/{rest}" if rest else f"{pkg_dir}/src"
            found = _resolve_with_exts(base, all_files_set, _JS_TS_EXTS)
            if found:
                return found
            if not rest:
                found_root = _resolve_with_exts(pkg_dir, all_files_set, _JS_TS_EXTS)
                if found_root:
                    return found_root
    return None


def extract_file_imports(
    rel_path: str,
    text: str,
    all_files_set: set[str],
    configs: dict[str, Any],
) -> list[str]:
    """Extract resolved internal file imports for a single source file."""
    ext = PurePosixPath(rel_path).suffix.lower()
    found: set[str] = set()

    if ext == ".py":
        try:
            tree = ast.parse(text)
        except SyntaxError:
            return []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    found.update(_resolve_python_target(rel_path, alias.name, 0, [], all_files_set))
            elif isinstance(node, ast.ImportFrom):
                names = [alias.name for alias in node.names]
                found.update(
                    _resolve_python_target(rel_path, node.module, node.level, names, all_files_set)
                )
        return sorted(found)

    cleaned = _strip_code_comments(text)
    if ext in _JS_TS_EXTS:
        for match in _JS_IMPORT_RE.finditer(cleaned):
            spec = match.group(1) or match.group(2)
            if not spec:
                continue
            resolved = _resolve_ts_spec(rel_path, spec, all_files_set, configs)
            if resolved and resolved != rel_path:
                found.add(resolved)
        return sorted(found)

    if ext == ".go":
        go_specs: list[str] = _GO_IMPORT_SINGLE_RE.findall(cleaned)
        for block in _GO_IMPORT_BLOCK_RE.findall(cleaned):
            go_specs.extend(_GO_QUOTED_RE.findall(block))
        go_modules: list[tuple[str, str]] = configs.get("goModules", [])
        for spec in go_specs:
            for mod_dir, prefix in go_modules:
                if spec == prefix or spec.startswith(f"{prefix}/"):
                    sub = spec[len(prefix) :].lstrip("/")
                    pkg_dir = "/".join(p for p in (mod_dir, sub) if p)
                    for candidate in all_files_set:
                        if candidate.endswith(".go") and not candidate.endswith("_test.go"):
                            cand_dir = PurePosixPath(candidate).parent.as_posix()
                            cand_dir = "" if cand_dir == "." else cand_dir
                            if cand_dir == pkg_dir and candidate != rel_path:
                                found.add(candidate)
                                break
        return sorted(found)

    if ext == ".rs":
        parent = PurePosixPath(rel_path).parent.as_posix()
        base = "" if parent == "." else parent
        for mod in _RS_USE_RE.findall(cleaned):
            for cand in (f"src/{mod}.rs", f"src/{mod}/mod.rs"):
                if cand in all_files_set and cand != rel_path:
                    found.add(cand)
        for mod in _RS_MOD_RE.findall(cleaned):
            for cand in (
                f"{base}/{mod}.rs" if base else f"{mod}.rs",
                f"{base}/{mod}/mod.rs" if base else f"{mod}/mod.rs",
            ):
                if cand in all_files_set and cand != rel_path:
                    found.add(cand)
        return sorted(found)

    if ext in {".java", ".cs"}:
        regex = _JAVA_IMPORT_RE if ext == ".java" else _CS_USING_RE
        for spec in regex.findall(cleaned):
            tail = spec.replace(".", "/")
            suffix = ".java" if ext == ".java" else ".cs"
            for candidate in all_files_set:
                if candidate.endswith(suffix) and tail in candidate and candidate != rel_path:
                    found.add(candidate)
                    break
        return sorted(found)

    return []


def _is_test_file(rel_path: str) -> bool:
    parts = [p.lower() for p in PurePosixPath(rel_path).parts]
    name = parts[-1]
    if any(seg in {"tests", "test", "__tests__", "spec", "specs"} for seg in parts[:-1]):
        return True
    return (
        name.startswith("test_")
        or name.endswith(("_test.py", "_test.go", "test.java", "tests.cs"))
        or ".test." in name
        or ".spec." in name
    )


def _classify_layer(key: str, node_type: str) -> str:
    if node_type in {"config", "docs", "infra"}:
        return node_type
    parts = [p.lower() for p in PurePosixPath(key).parts]
    for layer, names in _LAYER_PATTERNS:
        if any(p in names for p in parts):
            return layer
    if node_type == "entry":
        return "entry"
    return "core"


def _module_key_for_code(rel_path: str) -> str:
    parts = PurePosixPath(rel_path).parts
    if len(parts) == 1:
        return rel_path
    top = parts[0].lower()
    if top == "src" and len(parts) >= 4:
        return "/".join(parts[:3])
    if top in _GROUP_SUBDIR_ROOTS and len(parts) >= 3:
        return "/".join(parts[:2])
    return parts[0]


def _collapse_keys_if_needed(keys_map: dict[str, str], max_nodes: int) -> dict[str, str]:
    unique = set(keys_map.values())
    if len(unique) <= max_nodes:
        return keys_map
    collapsed = dict(keys_map)
    while len(set(collapsed.values())) > max_nodes:
        deepest = max(
            set(collapsed.values()),
            key=lambda k: len(PurePosixPath(k).parts),
        )
        parts = PurePosixPath(deepest).parts
        if len(parts) <= 1:
            break
        parent = "/".join(parts[:-1])
        for rel, cur in list(collapsed.items()):
            if cur == deepest:
                collapsed[rel] = parent
    return collapsed


def _detect_cycle_edges(
    node_ids: list[str], adj: dict[str, set[str]]
) -> tuple[list[list[str]], set[tuple[str, str]]]:
    color: dict[str, int] = {}
    stack: list[str] = []
    seen_sigs: set[tuple[str, ...]] = set()
    cycles: list[list[str]] = []
    cycle_edges: set[tuple[str, str]] = set()

    def dfs(u: str) -> None:
        color[u] = 1
        stack.append(u)
        for v in sorted(adj.get(u, set())):
            state = color.get(v, 0)
            if state == 1:
                idx = stack.index(v)
                body = tuple(stack[idx:])
                min_i = min(range(len(body)), key=lambda i: body[i])
                sig = body[min_i:] + body[:min_i]
                if sig not in seen_sigs:
                    seen_sigs.add(sig)
                    cycles.append([*body, v])
                for pos in range(len(body)):
                    a = body[pos]
                    b = body[(pos + 1) % len(body)]
                    cycle_edges.add((a, b))
            elif state == 0 and v in adj:
                dfs(v)
        stack.pop()
        color[u] = 2

    for nid in sorted(node_ids):
        if color.get(nid, 0) == 0:
            dfs(nid)
    return cycles, cycle_edges


def _check_preflight(repo_root: Path, rel_files: list[str]) -> dict[str, Any]:
    managed = ("AGENTS.md", "README.md", ".githooks/pre-commit", "goat/config.toml")
    existing_files = [p for p in managed if p in rel_files]
    md_issues: list[dict[str, Any]] = []
    for rel in rel_files:
        if not rel.lower().endswith(".md"):
            continue
        if PurePosixPath(rel).name.startswith("_"):
            continue
        if rel.startswith(("goat/camp/", "literature/archive/")):
            continue
        text = _read_text_safe(repo_root, rel, max_bytes=200_000)
        if text is None:
            continue
        parent_posix = PurePosixPath(rel).parent
        parent = repo_root if parent_posix.as_posix() == "." else repo_root / parent_posix
        fence_char: str | None = None
        fence_len = 0
        fence_line = 0
        for line_no, line in enumerate(text.splitlines(), start=1):
            if fence_char is not None:
                stripped = line.lstrip(" ")
                run = len(stripped) - len(stripped.lstrip(fence_char))
                if run >= fence_len and stripped[run:].strip() == "":
                    fence_char = None
                    fence_len = 0
                continue
            m = _FENCE_RE.match(line)
            if m is not None:
                marker = m.group(1)
                if marker[0] != "`" or "`" not in line[m.end() :]:
                    fence_char = marker[0]
                    fence_len = len(marker)
                    fence_line = line_no
                    continue
            scannable = _INLINE_CODE_RE.sub("", line)
            for lm in _MD_LINK_RE.finditer(scannable):
                raw = _LINK_TITLE_RE.sub("", lm.group(1).strip()).strip()
                if raw.startswith("<") and ">" in raw:
                    raw = raw[1 : raw.index(">")].strip()
                if not raw or raw.startswith("#") or raw.lower().startswith(_EXTERNAL_SCHEMES):
                    continue
                path_part, _, _anchor = raw.partition("#")
                if not path_part:
                    continue
                if path_part.startswith("/") and not path_part.startswith("//"):
                    joined = os.path.join(str(repo_root), path_part.lstrip("/"))
                    cand = Path(os.path.normpath(joined))
                else:
                    cand = Path(os.path.normpath(os.path.join(str(parent), path_part)))
                if not cand.exists():
                    md_issues.append(
                        {
                            "path": rel,
                            "line": line_no,
                            "rule": "broken-link",
                            "message": f"Broken relative link: {raw}",
                        }
                    )
        if fence_char is not None:
            md_issues.append(
                {
                    "path": rel,
                    "line": fence_line,
                    "rule": "unclosed-fence",
                    "message": "Unclosed fenced code block",
                }
            )
    return {
        "existingFiles": existing_files,
        "hasExistingHooks": ".githooks/pre-commit" in existing_files,
        "mdIssueCount": len(md_issues),
        "mdIssues": md_issues[:40],
        "summary": (
            f"{len(md_issues)} Markdown issue(s) and {len(existing_files)} existing managed file(s)"
        ),
    }


def scan_repository(repo_root: Path) -> dict[str, Any]:
    """Run deterministic brownfield reconnaissance and return survey JSON payload."""
    root = repo_root.resolve()
    rel_files, is_git = list_project_files(root)
    all_files_set = set(rel_files)
    configs = load_resolver_configs(root, rel_files)
    churn = _get_git_churn(root, is_git)
    commit_hash = _get_git_head(root, is_git)
    dirty_files = _get_git_dirty_files(root, is_git)
    freshness = "unknown" if not is_git else ("dirty" if dirty_files else "fresh")

    code_files = [rel for rel in rel_files if PurePosixPath(rel).suffix.lower() in _CODE_EXTS]
    file_imports: dict[str, list[str]] = {}
    for rel in code_files:
        text = _read_text_safe(root, rel)
        file_imports[rel] = (
            extract_file_imports(rel, text, all_files_set, configs) if text is not None else []
        )

    raw_mod_keys = {rel: _module_key_for_code(rel) for rel in code_files}
    mod_keys = _collapse_keys_if_needed(raw_mod_keys, _MAX_MODULE_NODES)

    mod_files: dict[str, list[str]] = {}
    for rel, key in mod_keys.items():
        mod_files.setdefault(key, []).append(rel)

    file_to_node: dict[str, str] = {}
    nodes: list[dict[str, Any]] = []
    prod_stems: dict[str, list[str]] = {}

    for key in sorted(mod_files):
        members = sorted(mod_files[key])
        is_test = all(_is_test_file(m) for m in members)
        has_entry = any(PurePosixPath(m).stem.lower() in _ENTRY_NAMES for m in members)
        node_type = "entry" if (has_entry and not is_test) else "module"
        node_id = f"mod:{key}"
        mod_churn = sum(churn.get(m, 0) for m in members)
        for m in members:
            file_to_node[m] = node_id
            if not is_test:
                stem = PurePosixPath(m).stem.lower()
                if stem not in {"__init__", "index"}:
                    prod_stems.setdefault(stem, []).append(node_id)
        nodes.append(
            {
                "id": node_id,
                "name": key,
                "type": node_type,
                "layer": _classify_layer(key, node_type),
                "fileCount": len(members),
                "files": members[:12],
                "churn": mod_churn,
                "isTest": is_test,
                "fanIn": 0,
                "fanOut": 0,
                "inCycle": False,
                "looseRockReasons": [],
                "hasHeuristicTest": is_test,
                "blastRadius": {"direct": [], "transitive": [], "count": 0},
            }
        )

    non_code_added = 0
    for rel in rel_files:
        if non_code_added >= _MAX_NON_CODE_NODES:
            break
        base = PurePosixPath(rel).name
        if rel in {"README.md", "AGENTS.md"}:
            ntype = "docs"
        elif rel in _CONFIG_FILENAMES or base in _CONFIG_FILENAMES:
            ntype = "config"
        elif base in _INFRA_FILENAMES or rel.startswith(".github/workflows/"):
            ntype = "infra"
        else:
            continue
        nid = f"{ntype}:{rel}"
        file_to_node[rel] = nid
        nodes.append(
            {
                "id": nid,
                "name": rel,
                "type": ntype,
                "layer": ntype,
                "fileCount": 1,
                "files": [rel],
                "churn": churn.get(rel, 0),
                "isTest": False,
                "fanIn": 0,
                "fanOut": 0,
                "inCycle": False,
                "looseRockReasons": [],
                "hasHeuristicTest": False,
                "blastRadius": {"direct": [], "transitive": [], "count": 0},
            }
        )
        non_code_added += 1

    node_by_id = {n["id"]: n for n in nodes}
    import_pairs: set[tuple[str, str]] = set()
    test_pairs: set[tuple[str, str]] = set()
    intra_counts: Counter[str] = Counter()
    total_mod_refs: Counter[str] = Counter()
    dir_pair_counts: Counter[tuple[str, str]] = Counter()

    for src_file, targets in file_imports.items():
        src_nid = file_to_node.get(src_file)
        if src_nid is None:
            continue
        src_is_test = bool(node_by_id[src_nid]["isTest"])
        src_stem = PurePosixPath(src_file).stem.lower()
        for tgt_file in targets:
            tgt_nid = file_to_node.get(tgt_file)
            if tgt_nid is None:
                continue
            if src_nid == tgt_nid:
                intra_counts[src_nid] += 1
                total_mod_refs[src_nid] += 1
                continue
            total_mod_refs[src_nid] += 1
            total_mod_refs[tgt_nid] += 1
            tgt_is_test = bool(node_by_id[tgt_nid]["isTest"])
            if src_is_test and not tgt_is_test:
                test_pairs.add((tgt_nid, src_nid))
            else:
                import_pairs.add((src_nid, tgt_nid))
                s_dir = node_by_id[src_nid]["layer"]
                t_dir = node_by_id[tgt_nid]["layer"]
                if s_dir != t_dir:
                    dir_pair_counts[(s_dir, t_dir)] += 1
        if src_is_test and src_stem.startswith("test_"):
            target_stem = src_stem[5:]
            for prod_nid in prod_stems.get(target_stem, []):
                test_pairs.add((prod_nid, src_nid))
        elif src_is_test and (".test" in src_stem or ".spec" in src_stem):
            base_stem = src_stem.split(".", 1)[0]
            for prod_nid in prod_stems.get(base_stem, []):
                test_pairs.add((prod_nid, src_nid))

    adj: dict[str, set[str]] = {n["id"]: set() for n in nodes}
    rev_adj: dict[str, set[str]] = {n["id"]: set() for n in nodes}
    for s, t in import_pairs:
        adj[s].add(t)
        rev_adj[t].add(s)

    cycles, cycle_edges = _detect_cycle_edges(list(node_by_id), adj)
    edges: list[dict[str, Any]] = []
    for s, t in sorted(import_pairs):
        edge_type = "cycle" if (s, t) in cycle_edges else "imports"
        edges.append({"source": s, "target": t, "type": edge_type})
        if edge_type == "cycle":
            node_by_id[s]["inCycle"] = True
            node_by_id[t]["inCycle"] = True
    for prod_nid, test_nid in sorted(test_pairs):
        edges.append(
            {"source": prod_nid, "target": test_nid, "type": "tested_by", "heuristic": True}
        )
        node_by_id[prod_nid]["hasHeuristicTest"] = True

    for nid, node in node_by_id.items():
        node["fanOut"] = len(adj[nid])
        node["fanIn"] = len(rev_adj[nid])
        direct = sorted(rev_adj[nid])
        visited = set(direct)
        queue: deque[str] = deque(direct)
        while queue:
            cur = queue.popleft()
            for dep in rev_adj.get(cur, set()):
                if dep != nid and dep not in visited:
                    visited.add(dep)
                    queue.append(dep)
        transitive = sorted(visited - set(direct))
        node["blastRadius"] = {
            "direct": direct,
            "transitive": transitive,
            "count": len(visited),
        }

    fan_outs = sorted(n["fanOut"] for n in nodes)
    fan_ins = sorted(n["fanIn"] for n in nodes)
    churns = sorted(n["churn"] for n in nodes if n["churn"] > 0)
    high_fanout_cut = fan_outs[max(0, int(len(fan_outs) * 0.85))] if fan_outs else 1
    low_fanin_cut = fan_ins[min(len(fan_ins) - 1, int(len(fan_ins) * 0.25))] if fan_ins else 0
    high_churn_cut = churns[max(0, int(len(churns) * 0.75))] if churns else 999

    entry_candidates: list[dict[str, Any]] = []
    for n in nodes:
        score = 0
        if n["name"] == "README.md":
            score += 5
        elif n["type"] == "entry":
            score += 3
        if len(PurePosixPath(n["name"]).parts) <= 2:
            score += 1
        if n["fanOut"] >= high_fanout_cut and n["fanOut"] > 0:
            score += 1
        if n["fanIn"] <= low_fanin_cut:
            score += 1
        if score >= 3 and not n["isTest"]:
            entry_candidates.append({"id": n["id"], "name": n["name"], "score": score})

        reasons: list[str] = []
        if n["inCycle"]:
            reasons.append("import-cycle")
        if n["fanIn"] >= 4:
            reasons.append(f"high-fan-in ({n['fanIn']})")
        if n["churn"] >= high_churn_cut and n["churn"] >= 3:
            reasons.append(f"high-churn ({n['churn']})")
        if n["type"] in {"module", "entry"} and not n["isTest"] and not n["hasHeuristicTest"]:
            if n["fanIn"] >= 2 or n["churn"] >= 2:
                reasons.append("no-heuristic-test-link")
        n["looseRockReasons"] = reasons

    entry_candidates.sort(key=lambda c: (-c["score"], c["id"]))
    bfs_start = next(
        (c["id"] for c in entry_candidates if node_by_id[c["id"]]["type"] in {"entry", "module"}),
        nodes[0]["id"] if nodes else None,
    )
    bfs_order: list[str] = []
    if bfs_start is not None:
        seen_bfs = {bfs_start}
        q: deque[str] = deque([bfs_start])
        while q:
            cur = q.popleft()
            bfs_order.append(cur)
            for nxt in sorted(adj.get(cur, set())):
                if nxt not in seen_bfs:
                    seen_bfs.add(nxt)
                    q.append(nxt)

    clusters = [
        sorted([s, t])
        for s, t in sorted(import_pairs)
        if s < t and (t, s) in import_pairs
    ]
    intra_density = {
        nid: round(intra_counts[nid] / total_mod_refs[nid], 2)
        for nid in sorted(node_by_id)
        if total_mod_refs[nid] > 0
    }
    inter_group = [
        {"from": s, "to": t, "count": cnt}
        for (s, t), cnt in sorted(dir_pair_counts.items())
    ]

    preflight = _check_preflight(root, rel_files)
    changed_nids = sorted({file_to_node[f] for f in dirty_files if f in file_to_node})
    unmapped = sorted(f for f in dirty_files if f not in file_to_node)
    affected_nids: set[str] = set()
    for cid in changed_nids:
        affected_nids.update(adj.get(cid, set()))
        affected_nids.update(rev_adj.get(cid, set()))
    affected_nids.difference_update(changed_nids)
    affected_layers = sorted(
        {node_by_id[nid]["layer"] for nid in [*changed_nids, *affected_nids]}
    )
    risk_flags: list[str] = []
    if any(node_by_id[nid]["looseRockReasons"] for nid in changed_nids):
        risk_flags.append("complex_change")
    if len(affected_layers) > 1:
        risk_flags.append("cross_layer")
    if len(affected_nids) > 5:
        risk_flags.append("wide_blast_radius")
    if unmapped:
        risk_flags.append("unmapped_files")

    survey: dict[str, Any] = {
        "schemaVersion": 1,
        "projectName": configs["projectName"],
        "repoRootName": root.name,
        "gitCommitHash": commit_hash,
        "freshness": freshness,
        "totalFilesScanned": len(rel_files),
        "totalCodeFiles": len(code_files),
        "layers": [layer for layer in _LAYER_ORDER if any(n["layer"] == layer for n in nodes)],
        "nodes": nodes,
        "edges": edges,
        "entryPointCandidates": entry_candidates[:6],
        "bfsOrder": bfs_order,
        "cycles": cycles,
        "tightlyCoupledClusters": clusters,
        "interGroupImports": inter_group,
        "intraGroupDensity": intra_density,
        "preflight": preflight,
        "diffRisk": {
            "dirtyFileCount": len(dirty_files),
            "changedNodes": changed_nids,
            "affectedNodes": sorted(affected_nids),
            "affectedLayers": affected_layers,
            "unmappedFiles": unmapped[:20],
            "riskFlags": risk_flags,
        },
        "toolchain": {
            "pythonTools": configs["pythonTools"],
            "jsScripts": sorted(configs["scripts"]),
            "goModules": [m[1] for m in configs["goModules"]],
        },
    }
    return survey


def build_default_blueprint(survey: dict[str, Any]) -> dict[str, Any]:
    """Generate a pragmatic brownfield baa init blueprint from survey signals."""
    toolchain = survey.get("toolchain", {})
    py_tools: list[str] = toolchain.get("pythonTools", [])
    js_scripts: list[str] = toolchain.get("jsScripts", [])
    preflight = survey.get("preflight", {})
    has_existing_hooks = bool(preflight.get("hasExistingHooks"))

    fast_cmds: list[str] = []
    full_cmds: list[str] = []
    for tool, cmd in (
        ("ruff", 'ruff check .'),
        ("tach", 'tach check'),
    ):
        if tool in py_tools:
            fast_cmds.append(f'{{ id = "{tool}", cmd = {json.dumps(cmd.split())} }}')
    for tool, cmd in (
        ("pyright", 'pyright'),
        ("mypy", 'mypy .'),
        ("pytest", 'pytest -q'),
    ):
        if tool in py_tools:
            full_cmds.append(f'{{ id = "{tool}", cmd = {json.dumps(cmd.split())} }}')
    if "lint" in js_scripts:
        fast_cmds.append('{ id = "js-lint", cmd = ["npm", "run", "lint"] }')
    if "test" in js_scripts:
        full_cmds.append('{ id = "js-test", cmd = ["npm", "test"] }')

    packs_craft = ["text-style.md", "debugging.md", "testing.md", "review.md", "commit.md"]
    packs_checks = ["floor_guard.py"]
    if survey.get("cycles"):
        packs_checks.append("one_way_src_boundary.py")

    protected = [
        "goat/config.toml",
        "goat/LAWS.md",
        ".githooks/*",
    ]
    for cfg in ("pyproject.toml", "tach.toml", "package.json", "tsconfig.json"):
        if any(n["name"] == cfg for n in survey.get("nodes", [])):
            protected.append(cfg)

    init_cmd = "baa init --profile prod --mode guided --reviewer both"
    if has_existing_hooks:
        init_cmd += "  # inspect existing .githooks/pre-commit first"

    loose = [n["name"] for n in survey.get("nodes", []) if n.get("looseRockReasons")][:5]
    return {
        "initCommand": init_cmd,
        "recommendedProfile": "prod",
        "recommendedMode": "guided",
        "configDraft": {
            "protectedFiles": protected,
            "fastCommands": fast_cmds,
            "fullCommands": full_cmds,
        },
        "packsCraft": packs_craft,
        "packsChecks": packs_checks,
        "adr000Draft": (
            f"Baseline Architecture for {survey['projectName']}: "
            f"{len(survey.get('nodes', []))} nodes across layers "
            f"{', '.join(survey.get('layers', []))}. "
            + (
                f"Prioritize refactoring Loose Rocks: {', '.join(loose)}."
                if loose
                else "No major Loose Rocks detected in module scan."
            )
        ),
        "preflightActions": [
            f"{item['path']}:{item['line']} [{item['rule']}] {item['message']}"
            for item in preflight.get("mdIssues", [])[:10]
        ],
    }


def build_default_tour(survey: dict[str, Any]) -> list[dict[str, Any]]:
    """Build a deterministic 5-6 stop starter tour when no custom tour.json is provided."""
    nodes: list[dict[str, Any]] = survey.get("nodes", [])
    by_id = {n["id"]: n for n in nodes}
    if not nodes:
        return []

    steps: list[dict[str, Any]] = []
    entries = [c["id"] for c in survey.get("entryPointCandidates", []) if c["id"] in by_id]
    if entries:
        steps.append(
            {
                "title": "Trailhead & Entrypoints",
                "description": (
                    "Start at the top-scored entrypoints and root documentation to see "
                    "how this repository boots and presents its public surface."
                ),
                "nodeIds": entries[:3],
                "mood": "happy",
            }
        )

    bfs_nodes = [nid for nid in survey.get("bfsOrder", []) if nid in by_id]
    mid_core = [nid for nid in bfs_nodes[1:] if by_id[nid]["layer"] in {"api", "service", "core"}]
    if mid_core:
        steps.append(
            {
                "title": "Core Architecture Flow",
                "description": (
                    "Follow forward imports outward from the main entrypoint. These ledges "
                    "carry the primary orchestration and domain logic."
                ),
                "nodeIds": mid_core[:4],
                "mood": "happy",
            }
        )

    loose = sorted(
        (n for n in nodes if n.get("looseRockReasons")),
        key=lambda n: (-int(n["inCycle"]), -n["blastRadius"]["count"], -n["churn"]),
    )
    if loose:
        steps.append(
            {
                "title": "Loose Rocks & Refactor Risks",
                "description": (
                    "Watch your footing here: these modules show import cycles, high fan-in, "
                    "heavy git churn, or lack a heuristic test link. Check Blast Radius first."
                ),
                "nodeIds": [n["id"] for n in loose[:4]],
                "mood": "alert",
            }
        )

    data_or_cfg = [
        n["id"]
        for n in nodes
        if n["layer"] in {"data", "config", "infra"} and n["id"] not in (entries[:3])
    ]
    if data_or_cfg:
        steps.append(
            {
                "title": "Configs, Assets & Infrastructure",
                "description": (
                    "Manifests, templates, and CI configs shape every run. Put sensitive "
                    "config files in [protected].files before refactoring."
                ),
                "nodeIds": data_or_cfg[:4],
                "mood": "happy",
            }
        )

    tests = [n["id"] for n in nodes if n["isTest"]]
    if tests:
        steps.append(
            {
                "title": "Safety Ropes (Tests)",
                "description": (
                    "Heuristic tested_by links show which modules appear paired with tests. "
                    "Verify coverage directly before changing high-blast-radius ledges."
                ),
                "nodeIds": tests[:3],
                "mood": "happy",
            }
        )

    preflight = survey.get("preflight", {})
    if preflight.get("mdIssueCount", 0) > 0 or preflight.get("existingFiles"):
        pf_nodes = [
            n["id"] for n in nodes if n["name"] in preflight.get("existingFiles", [])
        ] or [nodes[0]["id"]]
        steps.append(
            {
                "title": "Trailhead Check Before baa init",
                "description": (
                    f"Pre-flight found {preflight.get('mdIssueCount', 0)} Markdown issue(s) "
                    f"and {len(preflight.get('existingFiles', []))} existing governance file(s). "
                    "Inspect the Init Blueprint tab to resolve conflicts cleanly."
                ),
                "nodeIds": pf_nodes[:3],
                "mood": "helmet",
            }
        )

    return [{"order": idx, **step} for idx, step in enumerate(steps, start=1)]


def validate_tour(tour: object, valid_node_ids: set[str]) -> list[str]:
    """Validate tour JSON structure, sequential order, and real node IDs."""
    if not isinstance(tour, list) or not tour:
        return ["Tour must be a non-empty JSON array of steps."]
    errors: list[str] = []
    for idx, step in enumerate(tour, start=1):
        if not isinstance(step, dict):
            errors.append(f"Step {idx}: must be a JSON object.")
            continue
        order = step.get("order")
        if isinstance(order, bool) or not isinstance(order, int) or order != idx:
            errors.append(f"Step {idx}: order must be sequential integer {idx}, got {order!r}.")
        title = step.get("title")
        if not isinstance(title, str) or not title.strip():
            errors.append(f"Step {idx}: title must be a non-empty string.")
        desc = step.get("description")
        if not isinstance(desc, str) or not desc.strip():
            errors.append(f"Step {idx}: description must be a non-empty string.")
        node_ids = step.get("nodeIds")
        if not isinstance(node_ids, list) or not node_ids:
            errors.append(f"Step {idx}: nodeIds must be a non-empty list.")
            continue
        for nid in node_ids:
            if not isinstance(nid, str) or nid not in valid_node_ids:
                errors.append(f"Step {idx}: unknown nodeId '{nid}'.")
    return errors


def render_html(
    survey: dict[str, Any],
    tour: list[dict[str, Any]],
    blueprint: dict[str, Any],
    template_path: Path,
) -> str:
    """Embed escaped JSON payload into the self-contained offline viewer.html template."""
    template = template_path.read_text(encoding="utf-8")
    payload = json.dumps(
        {"survey": survey, "tour": tour, "blueprint": blueprint},
        ensure_ascii=True,
    ).replace("</", r"<\/")
    return template.replace("__GOAT_SCOUT_DATA__", payload)


def _default_output_dir(repo_root: Path) -> Path:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", repo_root.name).strip("-") or "repo"
    digest = hashlib.sha256(str(repo_root.resolve()).encode("utf-8")).hexdigest()[:8]
    return Path(tempfile.gettempdir()) / "goat-scout" / f"{slug}-{digest}"


def _load_json_file(path: Path, label: str) -> object:
    try:
        raw = path.read_text(encoding="utf-8-sig")
        return json.loads(raw)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read {label} JSON '{path}': {exc}") from exc


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(
        prog="scout.py",
        description="Zero-dependency brownfield repo scout and offline animated goat tour.",
    )
    parser.add_argument("repo", type=Path, help="Path to target repository.")
    parser.add_argument("--render", action="store_true", help="Render standalone HTML tour.")
    parser.add_argument("--survey", type=Path, default=None, help="Existing survey.json input.")
    parser.add_argument("--tour", type=Path, default=None, help="Custom tour.json input.")
    parser.add_argument("--blueprint", type=Path, default=None, help="Custom blueprint JSON.")
    parser.add_argument("-o", "--output", type=Path, default=None, help="Output file path.")
    parser.add_argument("--open", action="store_true", help="Open rendered HTML in browser.")
    args = parser.parse_args(argv)

    repo_root: Path = args.repo
    if not repo_root.exists() or not repo_root.is_dir():
        print(f"[ERR] Target directory not found: {repo_root}", file=sys.stderr)
        return 2

    out_dir = _default_output_dir(repo_root)
    try:
        if args.survey is not None:
            raw_survey = _load_json_file(args.survey, "survey")
            if not isinstance(raw_survey, dict):
                raise ValueError("Survey JSON must be an object.")
            survey = raw_survey
        else:
            survey = scan_repository(repo_root)

        if not args.render:
            target = args.output if args.output is not None else out_dir / "survey.json"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(
                json.dumps(survey, indent=2, ensure_ascii=True) + "\n", encoding="utf-8"
            )
            print(
                f"[PASS] scout survey={target} "
                f"nodes={len(survey.get('nodes', []))} "
                f"edges={len(survey.get('edges', []))} "
                f"cycles={len(survey.get('cycles', []))} "
                f"md_issues={survey.get('preflight', {}).get('mdIssueCount', 0)}"
            )
            return 0

        valid_ids = {n["id"] for n in survey.get("nodes", []) if isinstance(n, dict) and "id" in n}
        if args.tour is not None:
            tour_obj = _load_json_file(args.tour, "tour")
            tour_errors = validate_tour(tour_obj, valid_ids)
            if tour_errors:
                for err in tour_errors:
                    print(f"[FAIL] {err}", file=sys.stderr)
                return 1
            assert isinstance(tour_obj, list)
            tour: list[dict[str, Any]] = [step for step in tour_obj if isinstance(step, dict)]
        else:
            tour = build_default_tour(survey)

        if args.blueprint is not None:
            bp_obj = _load_json_file(args.blueprint, "blueprint")
            if not isinstance(bp_obj, dict):
                raise ValueError("Blueprint JSON must be an object.")
            blueprint = bp_obj
        else:
            blueprint = build_default_blueprint(survey)

        template_path = Path(__file__).resolve().parent / "viewer.html"
        if not template_path.is_file():
            print(f"[ERR] Missing viewer template: {template_path}", file=sys.stderr)
            return 2

        html = render_html(survey, tour, blueprint, template_path)
        target_html = args.output if args.output is not None else out_dir / "goat-tour.html"
        target_html.parent.mkdir(parents=True, exist_ok=True)
        target_html.write_text(html, encoding="utf-8")
        print(
            f"[PASS] render html={target_html} "
            f"steps={len(tour)} "
            f"nodes={len(survey.get('nodes', []))}"
        )
        if args.open:
            webbrowser.open(target_html.resolve().as_uri())
        return 0
    except ValueError as exc:
        print(f"[ERR] {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"[ERR] File I/O failed: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
