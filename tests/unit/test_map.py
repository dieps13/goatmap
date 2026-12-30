"""Unit tests for baa.core.map symbol extraction, ranking, budgets, and safety."""

import hashlib
import os
import re
import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest

from baa.core.map import (
    DEFAULT_MAP_BUDGET,
    CodebaseMapResult,
    build_codebase_map,
    compute_map_nonce,
    format_codebase_map_text,
)
from baa.core.models import ConfigError, GitError, SafetyError


def _init_git_repo(repo_root: Path) -> None:
    subprocess.run(["git", "init"], cwd=repo_root, shell=False, check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"],
        cwd=repo_root,
        shell=False,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "Test User"],
        cwd=repo_root,
        shell=False,
        check=True,
        capture_output=True,
    )


def _write(repo_root: Path, rel: str, content: str) -> Path:
    path = repo_root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def test_multilanguage_extraction_and_no_secret_leaks(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    secret = "SECRET_VALUE_SHOULD_NOT_LEAK_9988"

    samples: dict[str, tuple[str, list[str]]] = {
        "lang/sample.py": (
            f"# comment {secret}\n"
            "class PyClass:\n"
            f"    def inner_method(self): return '{secret}'\n"
            "def py_func(): pass\n"
            "async def py_async(): pass\n"
            "def py_func(): pass\n",
            ["PyClass", "py_func", "py_async"],
        ),
        "lang/sample.ts": (
            f"// {secret}\n"
            "export default class TsClass {}\n"
            "export interface TsIface {}\n"
            "export type TsAlias = string;\n",
            ["TsClass", "TsIface", "TsAlias"],
        ),
        "lang/sample.tsx": (
            "export async function TsxView() { return null; }\n"
            "export const enum TsxMode { On }\n"
            "declare class TsxBase {}\n",
            ["TsxView", "TsxMode", "TsxBase"],
        ),
        "lang/sample.js": (
            f"const key = '{secret}';\n"
            "export function jsFunc() {}\n"
            "class JsClass {}\n"
            "export async function* jsGen() {}\n",
            ["jsFunc", "JsClass", "jsGen"],
        ),
        "lang/sample.jsx": (
            "export default function JsxCard() {}\n"
            "function jsxHelper() {}\n",
            ["JsxCard", "jsxHelper"],
        ),
        "lang/sample.mjs": (
            "export function mjsEntry() {}\n"
            "export class MjsRunner {}\n",
            ["mjsEntry", "MjsRunner"],
        ),
        "lang/sample.cjs": (
            "function cjsLoad() {}\n"
            "class CjsStore {}\n",
            ["cjsLoad", "CjsStore"],
        ),
        "lang/sample.go": (
            f"// {secret}\n"
            "func GoTop() {}\n"
            "func (s *Server) GoMethod() {}\n"
            "type GoStruct struct {}\n"
            "type GoIface interface {}\n",
            ["GoTop", "GoMethod", "GoStruct"],
        ),
        "lang/sample.rs": (
            f"// {secret}\n"
            "pub(crate) async fn rs_fn() {}\n"
            "pub struct RsStruct {}\n"
            "enum RsEnum {}\n"
            "pub trait RsTrait {}\n"
            "pub type RsAlias = u8;\n",
            ["rs_fn", "RsStruct", "RsEnum"],
        ),
        "lang/sample.java": (
            f"// {secret}\n"
            "public final class JavaCls {}\n"
            "public interface JavaIface {}\n"
            "public record JavaRec(String id) {}\n",
            ["JavaCls", "JavaIface", "JavaRec"],
        ),
        "lang/sample.cs": (
            "namespace Demo {\n"
            "    public sealed record class CsRec();\n"
            "    internal interface ICsRepo {}\n"
            "    public readonly struct CsPt {}\n"
            "}\n",
            ["CsRec", "ICsRepo", "CsPt"],
        ),
        "lang/sample.c": (
            f"// {secret}\n"
            "struct CNode var_only;\n"
            "struct CPoint {\n"
            "    int x;\n"
            "};\n"
            "typedef unsigned long c_ulong_t;\n"
            "enum CState { OK };\n",
            ["CPoint", "c_ulong_t", "CState"],
        ),
        "lang/sample.h": (
            "typedef struct {\n"
            "    int a;\n"
            "} HBox;\n"
            "typedef int (*h_cb_t)(int);\n"
            "struct HDecl;\n",
            ["HBox", "h_cb_t", "HDecl"],
        ),
        "lang/sample.cpp": (
            "class CppEngine : public Base {\n"
            "};\n"
            "enum class CppMode { Fast };\n"
            "struct CppCfg\n"
            "{\n"
            "};\n",
            ["CppEngine", "CppMode", "CppCfg"],
        ),
        "lang/sample.hpp": (
            "class HppWidget final {\n"
            "};\n"
            "typedef const char *hpp_cstr_t;\n",
            ["HppWidget", "hpp_cstr_t"],
        ),
    }
    for rel, (content, _expected) in samples.items():
        _write(tmp_path, rel, content)
    _write(tmp_path, "lang/empty.py", f"# only comment {secret}\nVALUE = '{secret}'\n")

    # Use a subfolder per extension so adaptive cap stays at 3/file for verification.
    result = build_codebase_map(tmp_path, budget_bytes=DEFAULT_MAP_BUDGET)
    assert result.truncated is False
    by_path = {entry.path: list(entry.symbols) for entry in result.entries}
    assert "lang/empty.py" not in by_path
    assert len(by_path) == len(samples)
    # 15 files in lang/ > 8, so cap is 1 symbol per file here.
    for rel, (_content, expected) in samples.items():
        assert by_path[rel] == [expected[0]]

    # Verify all 3 extracted symbols per file when placed in smaller groups.
    grouped_root = tmp_path.parent / (tmp_path.name + "_grouped")
    grouped_root.mkdir()
    _init_git_repo(grouped_root)
    idx = 0
    expected_grouped: dict[str, list[str]] = {}
    for rel, (content, expected) in samples.items():
        target_rel = f"g{idx // 5}/{Path(rel).name}"
        _write(grouped_root, target_rel, content)
        expected_grouped[target_rel] = expected
        idx += 1

    grouped_result = build_codebase_map(grouped_root, budget_bytes=DEFAULT_MAP_BUDGET)
    grouped_by_path = {entry.path: list(entry.symbols) for entry in grouped_result.entries}
    assert grouped_by_path == expected_grouped
    assert "inner_method" not in format_codebase_map_text(grouped_result)
    assert "CNode" not in format_codebase_map_text(grouped_result)
    assert secret not in format_codebase_map_text(grouped_result)


def test_shared_folder_prioritization(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    _write(tmp_path, "app/main.py", "def run_app(): pass\n")
    _write(tmp_path, "misc/other.py", "def other(): pass\n")
    _write(tmp_path, "zzz/last.py", "def last(): pass\n")
    _write(tmp_path, "pkg/util/fmt.py", "def fmt(): pass\n")
    _write(tmp_path, "api/routes.py", "def route(): pass\n")
    _write(tmp_path, "core/engine.py", "def tick(): pass\n")

    result = build_codebase_map(tmp_path)
    assert [entry.path for entry in result.entries] == [
        "api/routes.py",
        "core/engine.py",
        "pkg/util/fmt.py",
        "app/main.py",
        "misc/other.py",
        "zzz/last.py",
    ]


def test_adaptive_per_folder_symbol_cap(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    body = "".join(f"def fn_{i}(): pass\n" for i in range(5))
    for i in range(8):
        _write(tmp_path, f"small/mod_{i}.py", body)
    for i in range(9):
        _write(tmp_path, f"large/mod_{i}.py", body)

    result = build_codebase_map(tmp_path, budget_bytes=8192)
    by_path = {entry.path: entry.symbols for entry in result.entries}
    for i in range(8):
        assert by_path[f"small/mod_{i}.py"] == ("fn_0", "fn_1", "fn_2")
    for i in range(9):
        assert by_path[f"large/mod_{i}.py"] == ("fn_0",)


def test_budget_enforcement_and_first_line_too_long(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    for i in range(20):
        _write(
            tmp_path,
            f"mod/file_{i:02d}_with_long_name.py",
            f"def symbol_{i:02d}_alpha(): pass\n",
        )

    for budget in (256, 512):
        result = build_codebase_map(tmp_path, budget_bytes=budget)
        assert result.truncated is True
        assert result.budget_bytes == budget
        assert len(result.body.encode("utf-8")) <= budget
        assert re.search(r"\.\.\. \(\+\d+ more\)$", result.body) is not None
        assert len(result.entries) < 20

    long_root = tmp_path.parent / (tmp_path.name + "_long_single")
    long_root.mkdir()
    _init_git_repo(long_root)
    long_name = "a" * 300
    _write(long_root, "x.py", f"def {long_name}(): pass\n")

    single = build_codebase_map(long_root, budget_bytes=256)
    assert single.truncated is True
    assert single.entries == ()
    assert single.body == "... (+1 more)"
    assert len(single.body.encode("utf-8")) <= 256


def test_nonce_fence_collision_retry_and_json_schema(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _init_git_repo(tmp_path)
    _write(tmp_path, "core/a.py", "def alpha(): pass\n")
    result = build_codebase_map(tmp_path)

    assert re.fullmatch(r"[0-9a-f]{12}", result.nonce) is not None
    expected_nonce = hashlib.sha256(result.body.encode("utf-8")).hexdigest()[:12]
    assert result.nonce == expected_nonce

    fenced = format_codebase_map_text(result)
    assert fenced == (
        f"<<<GOAT_MAP:{result.nonce}>>>\n"
        f"{result.body}\n"
        f"<<<END_GOAT_MAP:{result.nonce}>>>"
    )
    assert format_codebase_map_text(result, fence=False) == result.body

    # Test deterministic collision retry when body contains GOAT_MAP:<first-nonce>.
    colliding_body = "core/a.py: GOAT_MAP:deadbeef1234"
    seen_payloads: list[bytes] = []
    digests = iter(["deadbeef1234" + "0" * 52, "cafebabe5678" + "0" * 52])

    class FakeDigest:
        def __init__(self, value: str) -> None:
            self._value = value

        def hexdigest(self) -> str:
            return self._value

    def fake_sha256(data: bytes) -> FakeDigest:
        seen_payloads.append(data)
        return FakeDigest(next(digests))

    monkeypatch.setattr(hashlib, "sha256", fake_sha256)
    retried = compute_map_nonce(colliding_body)
    assert retried == "cafebabe5678"
    assert seen_payloads == [
        colliding_body.encode("utf-8"),
        colliding_body.encode("utf-8") + b":1",
    ]


def test_empty_repo_returns_empty_result(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    result = build_codebase_map(tmp_path)
    assert isinstance(result, CodebaseMapResult)
    assert result.body == ""
    assert result.entries == ()
    assert result.truncated is False
    assert format_codebase_map_text(result) == (
        f"<<<GOAT_MAP:{result.nonce}>>>\n<<<END_GOAT_MAP:{result.nonce}>>>"
    )
    assert format_codebase_map_text(result, fence=False) == ""


def test_skips_binary_non_utf8_goat_gitignored_and_deleted(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    _write(tmp_path, ".gitignore", "ignored.py\n")
    _write(tmp_path, "ignored.py", "def ignored_fn(): pass\n")
    _write(tmp_path, "goat/gear/internal.py", "def goat_internal(): pass\n")
    _write(tmp_path, "goat/camp/scratch.py", "def goat_tmp_fn(): pass\n")
    _write(tmp_path, "src/goat/real.py", "def src_goat_fn(): pass\n")
    _write(tmp_path, "src/tmp/real.py", "def src_tmp_fn(): pass\n")
    _write(tmp_path, "keep.py", "def kept(): pass\n")
    deleted = _write(tmp_path, "deleted.py", "def gone(): pass\n")
    subprocess.run(
        ["git", "add", "deleted.py"],
        cwd=tmp_path,
        shell=False,
        check=True,
        capture_output=True,
    )
    deleted.unlink()

    binary_py = tmp_path / "binary.py"
    binary_py.write_bytes(b"def bin_fn(): pass\n\x00\x01\x02")
    bad_utf8_py = tmp_path / "bad_utf8.py"
    bad_utf8_py.write_bytes(b"def utf_fn(): pass\n\x80\xff")
    bom_py = tmp_path / "bom.py"
    bom_py.write_bytes(b"\xef\xbb\xbfdef bom_fn(): pass\n")

    result = build_codebase_map(tmp_path)
    assert {entry.path: entry.symbols for entry in result.entries} == {
        "bom.py": ("bom_fn",),
        "keep.py": ("kept",),
        "src/goat/real.py": ("src_goat_fn",),
        "src/tmp/real.py": ("src_tmp_fn",),
    }


def test_public_symbols_prioritized_before_private_helpers(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    _write(
        tmp_path,
        "pkg/mod.py",
        "def _a(): pass\n"
        "def _b(): pass\n"
        "def _c(): pass\n"
        "def pub_one(): pass\n"
        "def pub_two(): pass\n",
    )
    result = build_codebase_map(tmp_path)
    assert result.entries[0].symbols == ("pub_one", "pub_two", "_a")


def test_errors_non_git_and_invalid_budgets(tmp_path: Path) -> None:
    with pytest.raises(GitError, match="not inside a git repository"):
        build_codebase_map(tmp_path)

    _init_git_repo(tmp_path)
    for bad_budget in (255, 65537, True, 0, -10):
        with pytest.raises(ConfigError, match="Map budget"):
            build_codebase_map(tmp_path, budget_bytes=bad_budget)


def test_refuses_symlink_junction_and_hardlink(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _init_git_repo(tmp_path)
    target = _write(tmp_path, "src/mod.py", "def alpha(): pass\n")
    real_is_symlink = Path.is_symlink
    real_lstat = os.lstat

    def fake_is_symlink(self: Path) -> bool:
        if self.name == "mod.py":
            return True
        return real_is_symlink(self)

    monkeypatch.setattr(Path, "is_symlink", fake_is_symlink)
    with pytest.raises(SafetyError, match="Symlink or junction refused"):
        build_codebase_map(tmp_path)

    monkeypatch.undo()

    resolved_target = target.resolve()

    def fake_junction_lstat(path: str | os.PathLike[str]) -> object:
        base = real_lstat(path)
        if Path(path).name == "src":
            return SimpleNamespace(st_mode=base.st_mode, st_nlink=1, st_reparse_tag=0xA0000003)
        return base

    monkeypatch.setattr(os, "lstat", fake_junction_lstat)
    with pytest.raises(SafetyError, match="Symlink or junction refused"):
        build_codebase_map(tmp_path)

    monkeypatch.undo()

    def fake_hardlink_lstat(path: str | os.PathLike[str]) -> object:
        base = real_lstat(path)
        if Path(path) in (target, resolved_target):
            return SimpleNamespace(st_mode=base.st_mode, st_nlink=2, st_reparse_tag=0)
        return base

    monkeypatch.setattr(os, "lstat", fake_hardlink_lstat)
    with pytest.raises(SafetyError, match="Hardlink refused"):
        build_codebase_map(tmp_path)


def test_map_missing_root_and_dangling_parent_symlink(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    missing = tmp_path / "does_not_exist"
    with pytest.raises(ConfigError, match="Directory not found"):
        build_codebase_map(missing)

    repo = tmp_path / "repo"
    repo.mkdir()
    _init_git_repo(repo)
    _write(repo, "src/link_dir/mod.py", "def hidden(): pass\n")
    real_is_symlink = Path.is_symlink

    def fake_dangling_parent(self: Path) -> bool:
        if self.name == "link_dir":
            return True
        return real_is_symlink(self)

    monkeypatch.setattr(Path, "is_symlink", fake_dangling_parent)
    with pytest.raises(SafetyError, match="Symlink or junction refused"):
        build_codebase_map(repo)


def test_map_strips_multiline_docstrings_and_block_comments(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    _write(
        tmp_path,
        "src/sample.py",
        '"""\ndef leaked_doc_fn():\n    pass\n"""\n\ndef real_fn() -> None:\n    pass\n',
    )
    _write(
        tmp_path,
        "src/sample.ts",
        "/*\nclass LeakedCommentClass {}\n*/\nexport function realTsFn() {}\n",
    )
    result = build_codebase_map(tmp_path)
    by_path = {entry.path: entry.symbols for entry in result.entries}
    assert by_path["src/sample.py"] == ("real_fn",)
    assert by_path["src/sample.ts"] == ("realTsFn",)


def test_map_sets_git_terminal_prompt_zero(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _init_git_repo(tmp_path)
    _write(tmp_path, "src/a.py", "def ok() -> None:\n    pass\n")
    real_run = subprocess.run
    seen_envs: list[dict[str, str]] = []

    def spy_run(
        cmd: list[str],
        **kwargs: object,
    ) -> subprocess.CompletedProcess[bytes] | subprocess.CompletedProcess[str]:
        if len(cmd) >= 2 and cmd[0] == "git" and cmd[1] == "ls-files":
            env = kwargs.get("env")
            if isinstance(env, dict):
                raw_env = cast(dict[object, object], env)
                seen_envs.append({str(k): str(v) for k, v in raw_env.items()})
        return real_run(cmd, **kwargs)  # type: ignore[call-overload]

    monkeypatch.setattr(subprocess, "run", spy_run)
    build_codebase_map(tmp_path)
    assert seen_envs
    assert seen_envs[0].get("GIT_TERMINAL_PROMPT") == "0"
    assert seen_envs[0].get("GIT_OPTIONAL_LOCKS") == "0"


def test_map_skips_vanished_file_and_errors_on_permission_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _init_git_repo(tmp_path)
    _write(tmp_path, "src/keep.py", "def keep() -> None:\n    pass\n")
    _write(tmp_path, "src/vanish.py", "def vanish() -> None:\n    pass\n")
    real_read_bytes = Path.read_bytes

    def fake_read_missing(self: Path) -> bytes:
        if self.name == "vanish.py":
            raise FileNotFoundError("deleted by peer")
        return real_read_bytes(self)

    monkeypatch.setattr(Path, "read_bytes", fake_read_missing)
    result = build_codebase_map(tmp_path)
    assert [entry.path for entry in result.entries] == ["src/keep.py"]

    def fake_read_perm(self: Path) -> bytes:
        if self.name == "vanish.py":
            raise PermissionError("access denied")
        return real_read_bytes(self)

    monkeypatch.setattr(Path, "read_bytes", fake_read_perm)
    with pytest.raises(SafetyError, match="Cannot read file"):
        build_codebase_map(tmp_path)
