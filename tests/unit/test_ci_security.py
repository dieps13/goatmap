"""Unit tests for vibe.gates.ci_security and docs/recipes/ci/ci_green.py."""

import importlib.util
import json
import os
import stat
import subprocess
import sys
import types
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import cast

import pytest

from vibe.core import (
    CommandsConfig,
    GatesConfig,
    PathsConfig,
    RepoConfig,
    VibeConfig,
)
from vibe.gates.ci_security import run_ci_security

_REPO_ROOT = Path(__file__).resolve().parents[2]
_CI_GREEN_PATH = _REPO_ROOT / "docs" / "recipes" / "ci" / "ci_green.py"
_PIN_A = "0123456789abcdef" * 2 + "01234567"
_PIN_B = "fedcba9876543210" * 2 + "89abcdef"
_SYNTH_TOKEN = "gh" + "p_" + ("x" * 36)


def _config() -> VibeConfig:
    return VibeConfig(
        version=1,
        repo=RepoConfig(),
        paths=PathsConfig(),
        gates=GatesConfig(),
        commands=CommandsConfig(),
    )


def _write_workflow(repo_root: Path, name: str, content: str) -> Path:
    path = repo_root / ".github" / "workflows" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def _load_ci_green() -> tuple[
    Callable[[object, Sequence[str]], tuple[int, list[str]]],
    Callable[[list[str] | None], int],
]:
    spec = importlib.util.spec_from_file_location("ci_green_recipe", _CI_GREEN_PATH)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    evaluate_fn = cast(
        Callable[[object, Sequence[str]], tuple[int, list[str]]],
        module.evaluate_ci_green,
    )
    main_fn = cast(Callable[[list[str] | None], int], module.main)
    return evaluate_fn, main_fn


def _run_ci_green_cli(
    args: list[str],
    *,
    stdin_text: str | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(_CI_GREEN_PATH), *args],
        input=stdin_text,
        capture_output=True,
        text=True,
        encoding="utf-8",
        shell=False,
        check=False,
    )


def test_ci_security_skips_when_workflows_dir_absent_or_empty(tmp_path: Path) -> None:
    absent = run_ci_security(tmp_path, _config())
    assert absent.id == "ci-security"
    assert absent.status == "skip"
    assert absent.findings == ()

    wf_dir = tmp_path / ".github" / "workflows"
    wf_dir.mkdir(parents=True)
    (wf_dir / "README.md").write_text("not a workflow\n", encoding="utf-8")

    empty = run_ci_security(tmp_path, _config())
    assert empty.id == "ci-security"
    assert empty.status == "skip"
    assert empty.findings == ()


def test_ci_security_passes_hardened_workflow_and_comment_edge_cases(tmp_path: Path) -> None:
    _write_workflow(
        tmp_path,
        "ci.yml",
        (
            "name: 'CI # safe'\n"
            "# uses: actions/checkout@v4\n"
            "# id-token: write\n"
            "on:\n"
            "  push:\n"
            "    branches: [main]\n"
            "  pull_request_target:\n"
            "    types: [opened]\n"
            "permissions: read-all # safe default\n"
            "jobs:\n"
            "  test:\n"
            "    runs-on: ubuntu-latest\n"
            "    steps:\n"
            f"      - uses: actions/checkout@{_PIN_A} # v4\n"
            "        with:\n"
            "          persist-credentials: false # required\n"
            "      - with: { persist-credentials: false }\n"
            f"        uses: actions/checkout@{_PIN_B}\n"
            "      - uses: ./.github/actions/local\n"
            "      - uses: docker://alpine:3.19\n"
            "      - name: Safe JS installs\n"
            "        run: |\n"
            "          # npm install should be ignored in comments\n"
            "          npm ci --ignore-scripts\n"
            "          pnpm install --ignore-scripts\n"
            "          yarn install --ignore-scripts\n"
            "          bun install --ignore-scripts\n"
            "          npm ci \\\n"
            "            --ignore-scripts\n"
            '          echo "npm install"\n'
            '          npm install "pkg#1" --ignore-scripts\n'
            "      - name: Folded safe install\n"
            "        run: >\n"
            "          npm ci\n"
            "          --ignore-scripts\n"
            "      - name: Non-run block scalar with fake yaml\n"
            "        with:\n"
            "          script: |\n"
            "            permissions: write-all\n"
            "            uses: evil/action@v1\n"
        ),
    )
    _write_workflow(
        tmp_path,
        "empty-perms.yaml",
        (
            "on: [push]\n"
            "permissions: {}\n"
            "jobs:\n"
            "  check:\n"
            "    runs-on: ubuntu-latest\n"
            "    steps:\n"
            "      - run: echo ok\n"
        ),
    )
    _write_workflow(
        tmp_path,
        "read-scopes.yml",
        (
            "on: pull_request\n"
            "permissions:\n"
            "  contents: read\n"
            "  pull-requests: read\n"
            "jobs:\n"
            "  check:\n"
            "    runs-on: ubuntu-latest\n"
            "    steps:\n"
            f"      - uses: actions/checkout@{_PIN_A}\n"
            "        with:\n"
            "          persist-credentials: false\n"
            "          ref: ${{ github.head_ref }}\n"
        ),
    )

    result = run_ci_security(tmp_path, _config())
    assert result.id == "ci-security"
    assert result.status == "pass"
    assert result.findings == ()


def test_ci_security_detects_unpinned_actions_and_redacts_values(tmp_path: Path) -> None:
    short_sha = "a" * 39
    long_sha = "b" * 41
    _write_workflow(
        tmp_path,
        "pins.yml",
        (
            "on: push\n"
            "permissions: { contents: read }\n"
            "jobs:\n"
            "  reusable:\n"
            "    uses: org/repo/.github/workflows/build.yml@v1\n"
            "  build:\n"
            "    runs-on: ubuntu-latest\n"
            "    steps:\n"
            "      - uses: actions/setup-python@v5\n"
            "      - uses: actions/setup-node@main\n"
            "      - uses: actions/cache\n"
            f"      - uses: actions/upload-artifact@{short_sha}\n"
            f"      - uses: actions/download-artifact@{long_sha}\n"
            f"      - uses: \"actions/setup-go@v5\" # {_PIN_A} {_SYNTH_TOKEN}\n"
        ),
    )

    result = run_ci_security(tmp_path, _config())
    assert result.status == "fail"
    assert [(f.path, f.line, f.rule) for f in result.findings] == [
        (".github/workflows/pins.yml", 5, "ci-unpinned-action"),
        (".github/workflows/pins.yml", 9, "ci-unpinned-action"),
        (".github/workflows/pins.yml", 10, "ci-unpinned-action"),
        (".github/workflows/pins.yml", 11, "ci-unpinned-action"),
        (".github/workflows/pins.yml", 12, "ci-unpinned-action"),
        (".github/workflows/pins.yml", 13, "ci-unpinned-action"),
        (".github/workflows/pins.yml", 14, "ci-unpinned-action"),
    ]
    serialized = json.dumps(result.to_dict())
    assert _SYNTH_TOKEN not in serialized
    assert "setup-python@v5" not in serialized


@pytest.mark.parametrize(
    ("name", "content", "expected"),
    [
        (
            "missing.yml",
            "on: push\njobs:\n  a:\n    runs-on: ubuntu-latest\n    steps:\n      - run: echo ok\n",
            [(".github/workflows/missing.yml", 1, "ci-broad-permissions")],
        ),
        (
            "empty.yml",
            (
                "on: push\n"
                "permissions:\n"
                "jobs:\n"
                "  a:\n"
                "    runs-on: ubuntu-latest\n"
                "    steps:\n"
                "      - run: echo ok\n"
            ),
            [(".github/workflows/empty.yml", 2, "ci-broad-permissions")],
        ),
        (
            "write-all.yml",
            (
                "on: push\n"
                "permissions: write-all\n"
                "jobs:\n"
                "  a:\n"
                "    runs-on: ubuntu-latest\n"
                "    steps:\n"
                "      - run: echo ok\n"
            ),
            [(".github/workflows/write-all.yml", 2, "ci-broad-permissions")],
        ),
        (
            "block-scopes.yml",
            (
                "on: push\n"
                "permissions:\n"
                "  contents: write\n"
                "  id-token: write\n"
                "jobs:\n"
                "  a:\n"
                "    runs-on: ubuntu-latest\n"
                "    steps:\n"
                "      - run: echo ok\n"
            ),
            [
                (".github/workflows/block-scopes.yml", 3, "ci-broad-permissions"),
                (".github/workflows/block-scopes.yml", 4, "ci-id-token-write"),
            ],
        ),
        (
            "flow-id-token.yml",
            (
                "on: push\n"
                "permissions: { contents: read, id-token: write }\n"
                "jobs:\n"
                "  a:\n"
                "    runs-on: ubuntu-latest\n"
                "    steps:\n"
                "      - run: echo ok\n"
            ),
            [(".github/workflows/flow-id-token.yml", 2, "ci-id-token-write")],
        ),
    ],
)
def test_ci_security_detects_permission_violations(
    tmp_path: Path,
    name: str,
    content: str,
    expected: list[tuple[str, int, str]],
) -> None:
    _write_workflow(tmp_path, name, content)

    result = run_ci_security(tmp_path, _config())
    assert result.status == "fail"
    assert [(f.path, f.line, f.rule) for f in result.findings] == expected


def test_ci_security_detects_persist_credentials_violations(tmp_path: Path) -> None:
    _write_workflow(
        tmp_path,
        "checkout.yml",
        (
            "on: push\n"
            "permissions: read-all\n"
            "jobs:\n"
            "  a:\n"
            "    runs-on: ubuntu-latest\n"
            "    steps:\n"
            f"      - uses: actions/checkout@{_PIN_A}\n"
            f"      - uses: actions/checkout@{_PIN_A}\n"
            "        with:\n"
            "          fetch-depth: 0\n"
            f"      - uses: actions/checkout@{_PIN_A}\n"
            "        with:\n"
            "          persist-credentials: true\n"
            f"      - uses: actions/checkout@{_PIN_A}\n"
            "        with:\n"
            '          persist-credentials: "false"\n'
        ),
    )

    result = run_ci_security(tmp_path, _config())
    assert result.status == "fail"
    assert [(f.path, f.line, f.rule) for f in result.findings] == [
        (".github/workflows/checkout.yml", 7, "ci-persist-credentials"),
        (".github/workflows/checkout.yml", 8, "ci-persist-credentials"),
        (".github/workflows/checkout.yml", 13, "ci-persist-credentials"),
        (".github/workflows/checkout.yml", 16, "ci-persist-credentials"),
    ]


@pytest.mark.parametrize(
    ("name", "on_block", "ref_expr"),
    [
        ("inline.yml", "on: pull_request_target\n", "${{ github.event.pull_request.head.sha }}"),
        ("list.yml", "on: [push, pull_request_target]\n", "${{ github.head_ref }}"),
        (
            "block-sha.yml",
            "on:\n  workflow_run:\n    workflows: [CI]\n",
            "${{ github.event.workflow_run.head_sha }}",
        ),
        (
            "quoted-on.yml",
            '"on":\n  workflow_run:\n    types: [completed]\n',
            '"${{ github.event.workflow_run.head_branch }}"',
        ),
    ],
)
def test_ci_security_detects_untrusted_checkout(
    tmp_path: Path,
    name: str,
    on_block: str,
    ref_expr: str,
) -> None:
    content = (
        on_block
        + "permissions: read-all\n"
        + "jobs:\n"
        + "  a:\n"
        + "    runs-on: ubuntu-latest\n"
        + "    steps:\n"
        + f"      - uses: actions/checkout@{_PIN_A}\n"
        + "        with:\n"
        + "          persist-credentials: false\n"
        + f"          ref: {ref_expr}\n"
    )
    _write_workflow(tmp_path, name, content)

    result = run_ci_security(tmp_path, _config())
    assert result.status == "fail"
    assert [(f.path, f.rule) for f in result.findings] == [
        (f".github/workflows/{name}", "ci-untrusted-checkout")
    ]
    assert "head" not in result.findings[0].message or "Untrusted head ref" in (
        result.findings[0].message
    )
    assert "workflow_run.head" not in json.dumps(result.to_dict())
    assert "pull_request.head" not in json.dumps(result.to_dict())


def test_ci_security_detects_js_install_without_ignore_scripts(tmp_path: Path) -> None:
    _write_workflow(
        tmp_path,
        "js.yml",
        (
            "on: push\n"
            "permissions: read-all\n"
            "jobs:\n"
            "  a:\n"
            "    runs-on: ubuntu-latest\n"
            "    steps:\n"
            "      - run: npm install\n"
            "      - run: npm ci # --ignore-scripts\n"
            "      - run: pnpm install --frozen-lockfile\n"
            "      - run: yarn install --immutable\n"
            "      - run: bun install\n"
            "      - run: npm ci --ignore-scripts && npm install\n"
            "      - run: npm ci --ignore-scripts=false\n"
            "      - run: |\n"
            "          npm ci --ignore-scripts\n"
            "          # npm install comment\n"
            "          CI=true npm ci\n"
            "      - run: >\n"
            "          npm install\n"
            "          --prefer-offline\n"
        ),
    )

    result = run_ci_security(tmp_path, _config())
    assert result.status == "fail"
    assert [(f.path, f.line, f.rule) for f in result.findings] == [
        (".github/workflows/js.yml", 7, "ci-js-ignore-scripts"),
        (".github/workflows/js.yml", 8, "ci-js-ignore-scripts"),
        (".github/workflows/js.yml", 9, "ci-js-ignore-scripts"),
        (".github/workflows/js.yml", 10, "ci-js-ignore-scripts"),
        (".github/workflows/js.yml", 11, "ci-js-ignore-scripts"),
        (".github/workflows/js.yml", 12, "ci-js-ignore-scripts"),
        (".github/workflows/js.yml", 13, "ci-js-ignore-scripts"),
        (".github/workflows/js.yml", 17, "ci-js-ignore-scripts"),
        (".github/workflows/js.yml", 19, "ci-js-ignore-scripts"),
    ]


def test_ci_security_orders_findings_deterministically_across_files(tmp_path: Path) -> None:
    _write_workflow(
        tmp_path,
        "z.yaml",
        "on: push\njobs:\n  a:\n    runs-on: ubuntu-latest\n    steps:\n      - run: npm ci\n",
    )
    _write_workflow(
        tmp_path,
        "a.yml",
        (
            "on: push\n"
            "jobs:\n"
            "  a:\n"
            "    runs-on: ubuntu-latest\n"
            "    steps:\n"
            "      - run: yarn install\n"
        ),
    )

    result = run_ci_security(tmp_path, _config())
    assert result.status == "fail"
    assert [(f.path, f.line, f.rule) for f in result.findings] == [
        (".github/workflows/a.yml", 1, "ci-broad-permissions"),
        (".github/workflows/a.yml", 6, "ci-js-ignore-scripts"),
        (".github/workflows/z.yaml", 1, "ci-broad-permissions"),
        (".github/workflows/z.yaml", 6, "ci-js-ignore-scripts"),
    ]


def test_ci_security_errors_on_encoding_size_nonregular_and_hardlink(tmp_path: Path) -> None:
    wf = _write_workflow(tmp_path, "bad.yml", "on: push\npermissions: read-all\n")

    wf.write_bytes(b"\xff\xfe bad utf8\n")
    assert run_ci_security(tmp_path, _config()).status == "error"

    wf.write_bytes("on: push\npermissions: read-all\n".encode("utf-16"))
    assert run_ci_security(tmp_path, _config()).status == "error"

    wf.write_bytes("on: push\npermissions: read-all\n".encode("utf-16-le"))
    assert run_ci_security(tmp_path, _config()).status == "error"

    wf.write_bytes(b"\xff\xfe\x00\x00" + b"a" * 8)
    assert run_ci_security(tmp_path, _config()).status == "error"

    wf.write_bytes(b"a" * ((2 * 1024 * 1024) + 1))
    assert run_ci_security(tmp_path, _config()).status == "error"

    wf.write_text("on: push\npermissions: read-all\n", encoding="utf-8")
    os.link(wf, tmp_path / ".github" / "workflows" / "linked.yml")
    res_hardlink = run_ci_security(tmp_path, _config())
    assert res_hardlink.status == "error"
    assert res_hardlink.findings[0].rule == "ci-security-error"
    (tmp_path / ".github" / "workflows" / "linked.yml").unlink()

    wf.unlink()
    wf.mkdir()
    res_dir = run_ci_security(tmp_path, _config())
    assert res_dir.status == "error"
    assert res_dir.findings[0].rule == "ci-security-error"


def test_ci_security_errors_on_workflows_file_not_dir(tmp_path: Path) -> None:
    github_dir = tmp_path / ".github"
    github_dir.mkdir()
    (github_dir / "workflows").write_text("not a dir\n", encoding="utf-8")

    result = run_ci_security(tmp_path, _config())
    assert result.status == "error"
    assert result.findings[0].rule == "ci-security-error"


def test_ci_security_errors_on_symlink_reparse_and_toctou(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    wf = _write_workflow(tmp_path, "ci.yml", "on: push\npermissions: read-all\n")

    original_is_symlink = Path.is_symlink

    def fake_is_symlink(self: Path) -> bool:
        if self.name == "ci.yml":
            return True
        return original_is_symlink(self)

    monkeypatch.setattr(Path, "is_symlink", fake_is_symlink)
    res_sym = run_ci_security(tmp_path, _config())
    assert res_sym.status == "error"
    assert res_sym.findings[0].rule == "ci-security-error"
    monkeypatch.setattr(Path, "is_symlink", original_is_symlink)

    original_lstat = os.lstat

    for tag in (0xA0000003, 0xA000000C, 0xA000001D):

        def fake_reparse_lstat(
            path: os.PathLike[str] | str,
            _tag: int = tag,
        ) -> os.stat_result | types.SimpleNamespace:
            if Path(path).name == "ci.yml":
                return types.SimpleNamespace(
                    st_mode=stat.S_IFREG | 0o644,
                    st_nlink=1,
                    st_size=30,
                    st_dev=1,
                    st_ino=1,
                    st_reparse_tag=_tag,
                )
            return original_lstat(path)

        monkeypatch.setattr(os, "lstat", fake_reparse_lstat)
        res_reparse = run_ci_security(tmp_path, _config())
        assert res_reparse.status == "error"
        assert res_reparse.findings[0].rule == "ci-security-error"

    monkeypatch.setattr(os, "lstat", original_lstat)
    real_fstat = os.fstat
    target_ino = wf.stat().st_ino

    def fake_fstat(fd: int) -> os.stat_result | types.SimpleNamespace:
        st = real_fstat(fd)
        if st.st_ino == target_ino:
            return types.SimpleNamespace(
                st_mode=st.st_mode,
                st_nlink=st.st_nlink,
                st_size=st.st_size,
                st_dev=st.st_dev,
                st_ino=st.st_ino + 1,
                st_reparse_tag=0,
            )
        return st

    monkeypatch.setattr(os, "fstat", fake_fstat)
    res_toctou = run_ci_security(tmp_path, _config())
    assert res_toctou.status == "error"
    assert res_toctou.findings[0].rule == "ci-security-error"


def test_ci_green_evaluate_good_bad_and_error() -> None:
    evaluate_ci_green, _ = _load_ci_green()

    code, msgs = evaluate_ci_green(
        {"lint": {"result": "success"}, "test": {"result": "success"}},
        ["lint", "test"],
    )
    assert code == 0
    assert msgs

    code_comma, _ = evaluate_ci_green(
        {"lint": {"result": "success"}, "test": {"result": "success"}},
        ["lint, test"],
    )
    assert code_comma == 0

    for bad_result in ("failure", "cancelled", "skipped", "neutral"):
        bad_code, bad_msgs = evaluate_ci_green(
            {"lint": {"result": "success"}, "test": {"result": bad_result}},
            ["lint", "test"],
        )
        assert bad_code == 1
        assert any(bad_result in msg for msg in bad_msgs)

    missing_code, missing_msgs = evaluate_ci_green(
        {"lint": {"result": "success"}},
        ["lint", "test"],
    )
    assert missing_code == 1
    assert any("Missing expected job: test" in msg for msg in missing_msgs)

    unlisted_code, unlisted_msgs = evaluate_ci_green(
        {
            "lint": {"result": "success"},
            "test": {"result": "success"},
            "extra": {"result": "success"},
        },
        ["lint", "test"],
    )
    assert unlisted_code == 1
    assert any("Unlisted unexpected job: extra" in msg for msg in unlisted_msgs)

    assert evaluate_ci_green({"lint": {"result": "success"}}, [])[0] == 2
    assert evaluate_ci_green({"lint": {"result": "success"}}, ["  "])[0] == 2
    assert evaluate_ci_green(["not-a-dict"], ["lint"])[0] == 2
    assert evaluate_ci_green({"lint": "success"}, ["lint"])[0] == 2
    assert evaluate_ci_green({"lint": {}}, ["lint"])[0] == 2
    assert evaluate_ci_green({"lint": {"result": 123}}, ["lint"])[0] == 2
    assert evaluate_ci_green({"lint": {"result": ""}}, ["lint"])[0] == 2


def test_ci_green_cli_and_main(tmp_path: Path) -> None:
    _, main_fn = _load_ci_green()

    ok_payload = json.dumps({"lint": {"result": "success"}, "test": {"result": "success"}})
    ok_proc = _run_ci_green_cli(
        ["--expect", "lint", "--expect", "test", "--needs-json", ok_payload]
    )
    assert ok_proc.returncode == 0
    assert "[PASS]" in ok_proc.stdout

    stdin_proc = _run_ci_green_cli(
        ["--expect", "lint,test", "--needs-json", "-"],
        stdin_text=ok_payload,
    )
    assert stdin_proc.returncode == 0

    needs_file = tmp_path / "needs.json"
    needs_file.write_text(
        json.dumps({"lint": {"result": "success"}, "test": {"result": "skipped"}}),
        encoding="utf-8",
    )
    fail_proc = _run_ci_green_cli(
        ["--expect", "lint,test", "--needs-json", str(needs_file)]
    )
    assert fail_proc.returncode == 1
    assert "[FAIL]" in fail_proc.stderr

    bad_json_proc = _run_ci_green_cli(["--expect", "lint", "--needs-json", "{bad"])
    assert bad_json_proc.returncode == 2
    assert "[ERR]" in bad_json_proc.stderr

    missing_file_proc = _run_ci_green_cli(
        ["--expect", "lint", "--needs-json", str(tmp_path / "missing.json")]
    )
    assert missing_file_proc.returncode == 2

    empty_expect_proc = _run_ci_green_cli(["--expect", " , ", "--needs-json", ok_payload])
    assert empty_expect_proc.returncode == 2

    bad_utf8_file = tmp_path / "bad.json"
    bad_utf8_file.write_bytes(b"\xff\xfe")
    bad_utf8_proc = _run_ci_green_cli(
        ["--expect", "lint", "--needs-json", str(bad_utf8_file)]
    )
    assert bad_utf8_proc.returncode == 2

    assert main_fn(["--expect", "lint"]) == 2
    assert main_fn(["--expect", "lint", "--needs-json", ok_payload]) == 1
    assert main_fn(["--expect", "lint,test", "--needs-json", ok_payload]) == 0


def test_ci_security_review_regression_bypasses(tmp_path: Path) -> None:
    sha = "a" * 40
    # JSON-style YAML 1.2 without space after :, multi-line flow on:, YAML anchor, job perms.
    _write_workflow(
        tmp_path,
        "json_style.yml",
        (
            "on: [\n"
            "  pull_request_target\n"
            "]\n"
            'permissions: &p {"id-token":"write"}\n'
            "jobs:\n"
            "  build:\n"
            "    runs-on: ubuntu-latest\n"
            '    permissions: {"contents":"write"}\n'
            "    steps:\n"
            f"      - uses: actions/checkout@{sha}\n"
            "        with:\n"
            "          persist-credentials: false\n"
            "          REF: |\n"
            "            ${{ github.event.pull_request.head.sha }}\n"
        ),
    )
    res_json = run_ci_security(tmp_path, _config())
    assert res_json.status == "fail"
    rules_json = {f.rule for f in res_json.findings}
    assert {"ci-id-token-write", "ci-broad-permissions", "ci-untrusted-checkout"}.issubset(
        rules_json
    )

    # workflow_run.pull_requests[0].head.sha and scalar permissions: write.
    _write_workflow(
        tmp_path,
        "pr_array.yml",
        (
            "on: &trig workflow_run\n"
            "permissions: write\n"
            "jobs:\n"
            "  b:\n"
            "    runs-on: ubuntu-latest\n"
            "    steps:\n"
            f"      - uses: actions/checkout@{sha}\n"
            '        with: {"persist-credentials":false,'
            '"ref":"${{ github.event.workflow_run.pull_requests[0].head.sha }}"}\n'
        ),
    )
    res_arr = run_ci_security(tmp_path, _config())
    arr_rules = {
        f.rule for f in res_arr.findings if f.path == ".github/workflows/pr_array.yml"
    }
    assert {"ci-broad-permissions", "ci-untrusted-checkout"}.issubset(arr_rules)

    # Shell wrappers, flags, quoted \n run, multiline quoted run, negated --ignore-scripts.
    _write_workflow(
        tmp_path,
        "shell_bypass.yml",
        (
            "on: push\n"
            "permissions: read-all\n"
            "jobs:\n"
            "  s:\n"
            "    runs-on: ubuntu-latest\n"
            "    steps:\n"
            '      - run: "echo ok\\nnpm install"\n'
            '      - run: "echo ok\n'
            '          npm ci"\n'
            "      - run: if [ -f lock ]; then npm --prefix web install; fi\n"
            "      - run: env -i npm i\n"
            "      - run: npm ci --ignore-scripts --no-ignore-scripts\n"
            "      - run: npm ci --ignore-scripts false\n"
            "      - run: npm ci --ignore-scripts=true\n"
        ),
    )
    res_shell = run_ci_security(tmp_path, _config())
    shell_findings = [
        f
        for f in res_shell.findings
        if f.path == ".github/workflows/shell_bypass.yml"
        and f.rule == "ci-js-ignore-scripts"
    ]
    assert len(shell_findings) == 6


def test_ci_green_review_regression_edge_cases() -> None:
    evaluate_ci_green, main_fn = _load_ci_green()

    # Duplicate JSON keys rejected (exit 2).
    dup = '{"lint":{"result":"failure"},"lint":{"result":"success"}}'
    assert main_fn(["--expect", "lint", "--needs-json", dup]) == 2

    # NUL byte in path rejected cleanly (exit 2).
    assert main_fn(["--expect", "lint", "--needs-json", "bad\x00path"]) == 2

    # Trailing whitespace in result fails (exit 1).
    code_ws, _ = evaluate_ci_green({"lint": {"result": "success "}}, ["lint"])
    assert code_ws == 1

    # UTF-8 BOM on stdin handled cleanly (exit 0).
    bom_proc = _run_ci_green_cli(
        ["--expect", "lint", "--needs-json", "-"],
        stdin_text='\ufeff{"lint":{"result":"success"}}',
    )
    assert bom_proc.returncode == 0
