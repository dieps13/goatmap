"""Unit tests for pure DAG parsing, glob overlap analysis, and evaluation."""

import os

import pytest

from vibe.core import dag
from vibe.core.dag import (
    DagNode,
    evaluate_work_dag,
    glob_matches_path,
    globs_lexically_overlap,
    parse_plan_dag_headers,
    validate_owns_glob,
)
from vibe.core.models import ConfigError


def test_parse_plan_dag_headers_merges_dedups_and_handles_none_markers() -> None:
    text = """
# Plan

- **depends-on:** build/v0-2/s1, build/v0-2/s2
- **Depends-On:** none
- **DEPENDS-ON:** build/v0-2/s2, build/v0-2/s3
- **Owns:** src//a.py, src/**/**/b.py
- **owns:** -
- **Owns:** src/a.py
- **Owns:**
"""
    deps, owns = parse_plan_dag_headers(
        text,
        work_id="build/v0-2/s4",
        plan_rel=".vibe/work/build/v0-2/s4/plan.md",
    )
    assert deps == ("build/v0-2/s1", "build/v0-2/s2", "build/v0-2/s3")
    assert owns == ("src/a.py", "src/**/b.py")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("  src/vibe/core/dag.py  ", "src/vibe/core/dag.py"),
        ("src//vibe///core/*.py", "src/vibe/core/*.py"),
        ("src/**/**/tests/*.py", "src/**/tests/*.py"),
    ],
)
def test_validate_owns_glob_normalizes_valid_patterns(raw: str, expected: str) -> None:
    assert validate_owns_glob(raw, plan_rel="build/v0-2/s1/plan.md") == expected


@pytest.mark.parametrize(
    "bad_pattern",
    [
        "",
        "   ",
        "../escape.py",
        "src/../a.py",
        "/abs/path.py",
        "//abs/path.py",
        r"src\win.py",
        "C:drive.py",
        "C:/drive.py",
        ".",
        "./src/a.py",
        "src/./a.py",
        "src/",
        "src/a.py\n",
        "src/\x9b31ma.py",
        "src/\x00a.py",
        "src/\na.py",
        "src/\x7fa.py",
    ],
)
def test_validate_owns_glob_rejects_invalid_patterns(bad_pattern: str) -> None:
    with pytest.raises(ConfigError, match="work-owns-invalid"):
        validate_owns_glob(bad_pattern, plan_rel="build/v0-2/s1/plan.md")


@pytest.mark.parametrize(
    "text",
    [
        "- **Owns:** a.py, , b.py\n",
        "- **Owns:** a.py,\n",
        "- **Owns:** ,a.py\n",
    ],
)
def test_parse_plan_dag_headers_rejects_empty_owns_token(text: str) -> None:
    with pytest.raises(ConfigError, match="work-owns-invalid"):
        parse_plan_dag_headers(text, work_id="s1", plan_rel="s1/plan.md")


@pytest.mark.parametrize(
    "bad_dep",
    [
        "a, , b",
        "../other",
        "/abs/id",
        r"build\s1",
        "C:slice",
        ".",
        "build/./s1",
        "build/\x01s1",
    ],
)
def test_parse_plan_dag_headers_rejects_invalid_depends_on(bad_dep: str) -> None:
    with pytest.raises(ConfigError, match="work-dag-unknown-dep"):
        parse_plan_dag_headers(
            f"- **Depends-On:** {bad_dep}\n",
            work_id="s2",
            plan_rel="s2/plan.md",
        )


def test_glob_matches_path_segment_and_class_semantics() -> None:
    assert glob_matches_path("src/a.py", "src/*.py") is True
    assert glob_matches_path("src/sub/a.py", "src/*.py") is False
    assert glob_matches_path("src/a.py", "src/**/*.py") is True
    assert glob_matches_path("src/sub/a.py", "src/**/*.py") is True
    assert glob_matches_path("src/sub/deep/a.py", "src/**/*.py") is True
    assert glob_matches_path("src/a.txt", "src/**/*.py") is False
    assert glob_matches_path("a.py", "[!a].py") is False
    assert glob_matches_path("b.py", "[!a].py") is True
    assert glob_matches_path("a[1.py", "a[1.py") is True
    assert glob_matches_path("src/axb.py", "src/a**b.py") is True
    assert glob_matches_path("src/a/b.py", "src/a**b.py") is False
    assert glob_matches_path("].py", "[]].py") is True
    assert glob_matches_path("", "**") is False


def test_globs_lexically_overlap_good_and_bad_pairs() -> None:
    assert globs_lexically_overlap("src/*.py", "src/sub/*.py") is False
    assert globs_lexically_overlap("[!a].py", "a.py") is False
    assert globs_lexically_overlap("[!a].py", "b.py") is True
    assert globs_lexically_overlap("[a-c].py", "[d-f].py") is False
    assert globs_lexically_overlap("[a-d].py", "[d-f].py") is True
    assert globs_lexically_overlap("src/vibe/core/*.py", "src/vibe/core/work.py") is True
    assert globs_lexically_overlap("src/**/*.py", "src/a/b.py") is True
    assert globs_lexically_overlap("src/**/*.py", "src/sub/a.py") is True
    assert globs_lexically_overlap("test_*.py", "*_work.py") is True
    assert globs_lexically_overlap("src/a.py", "src/a.py") is True
    assert globs_lexically_overlap("src/a[1.py", "src/a[1.py") is True
    assert globs_lexically_overlap("src/[z-a].py", "src/*.py") is False
    assert globs_lexically_overlap("src/**/*.py", "docs/**/*.py") is False
    assert globs_lexically_overlap("", "src/*.py") is False


def test_evaluate_work_dag_diamond_standalone_and_debug() -> None:
    nodes = [
        DagNode("S1", "DONE", "build", (), ("src/s1.py",)),
        DagNode("S2", "PENDING", "build", ("S1",), ("src/s2.py",)),
        DagNode("S3", "PENDING", "build", ("S1",), ("src/s3.py",)),
        DagNode("S4", "PENDING", "build", ("S2", "S3"), ("src/s4.py",)),
        DagNode("legacy/standalone", "PENDING", "legacy", (), ()),
        DagNode("debug/2026-01-01-bug", "PENDING", "debug", (), ("src/s2.py",)),
    ]
    result = evaluate_work_dag(nodes)
    assert result.statuses == {
        "S1": "DONE",
        "S2": "READY",
        "S3": "READY",
        "S4": "BLOCKED",
        "legacy/standalone": "PENDING",
        "debug/2026-01-01-bug": "PENDING",
    }
    assert result.overlap_issues == {}


def test_evaluate_work_dag_blocked_and_done_do_not_conflict() -> None:
    nodes = [
        DagNode("S0", "DONE", "build", (), ("src/shared.py",)),
        DagNode("S1", "IN_PROGRESS", "build", (), ("src/shared.py",)),
        DagNode("S2", "PENDING", "build", ("S1",), ("src/shared.py",)),
    ]
    result = evaluate_work_dag(nodes)
    assert result.statuses == {
        "S0": "DONE",
        "S1": "IN_PROGRESS",
        "S2": "BLOCKED",
    }
    assert result.overlap_issues == {}


def test_evaluate_work_dag_depended_on_pending_becomes_ready() -> None:
    nodes = [
        DagNode("S1", "PENDING", "build", (), ()),
        DagNode("S2", "PENDING", "build", ("S1",), ()),
    ]
    result = evaluate_work_dag(nodes)
    assert result.statuses == {"S1": "READY", "S2": "BLOCKED"}
    assert result.overlap_issues == {}


@pytest.mark.parametrize(
    ("status_a", "status_b", "pat_a", "pat_b"),
    [
        ("PENDING", "PENDING", "src/shared.py", "src/shared.py"),
        ("PENDING", "IN_PROGRESS", "src/vibe/core/*.py", "src/vibe/core/work.py"),
        ("IN_PROGRESS", "IN_PROGRESS", "src/**/*.py", "src/a/b.py"),
        ("PENDING", "IN_PROGRESS", "test_*.py", "*_work.py"),
    ],
)
def test_evaluate_work_dag_detects_concurrent_owns_overlaps(
    status_a: str,
    status_b: str,
    pat_a: str,
    pat_b: str,
) -> None:
    nodes = [
        DagNode("A", status_a, "build", (), (pat_a,)),
        DagNode("B", status_b, "build", (), (pat_b,)),
    ]
    result = evaluate_work_dag(nodes)
    assert len(result.overlap_issues["A"]) == 1
    assert len(result.overlap_issues["B"]) == 1
    rule_a, msg_a, _ = result.overlap_issues["A"][0]
    rule_b, msg_b, _ = result.overlap_issues["B"][0]
    assert rule_a == "work-owns-overlap"
    assert rule_b == "work-owns-overlap"
    assert "B" in msg_a and pat_a in msg_a and pat_b in msg_a
    assert "A" in msg_b and pat_b in msg_b and pat_a in msg_b


def test_evaluate_work_dag_detects_concrete_repo_file_overlap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _no_lexical_overlap(_a: str, _b: str) -> bool:
        return False

    monkeypatch.setattr(dag, "globs_lexically_overlap", _no_lexical_overlap)
    nodes = [
        DagNode("A", "PENDING", "build", (), ("src/**/*.py",)),
        DagNode("B", "IN_PROGRESS", "build", (), ("src/sub/mod.py",)),
    ]
    result = evaluate_work_dag(nodes, repo_files=("src/sub/mod.py", "README.md"))
    assert "A" in result.overlap_issues
    assert "B" in result.overlap_issues
    assert result.overlap_issues["A"][0][0] == "work-owns-overlap"


def test_evaluate_work_dag_rejects_self_two_and_three_node_cycles() -> None:
    with pytest.raises(ConfigError, match=r"work-dag-cycle.*A -> A"):
        evaluate_work_dag([DagNode("A", "PENDING", "build", ("A",), ())])

    with pytest.raises(ConfigError, match=r"work-dag-cycle.*A -> B -> A"):
        evaluate_work_dag(
            [
                DagNode("B", "PENDING", "build", ("A",), ()),
                DagNode("A", "PENDING", "build", ("B",), ()),
            ]
        )

    with pytest.raises(ConfigError, match=r"work-dag-cycle.*A -> B -> C -> A"):
        evaluate_work_dag(
            [
                DagNode("A", "PENDING", "build", ("B",), ()),
                DagNode("B", "PENDING", "build", ("C",), ()),
                DagNode("C", "PENDING", "build", ("A",), ()),
            ]
        )


def test_evaluate_work_dag_rejects_unknown_dependency() -> None:
    with pytest.raises(ConfigError, match="work-dag-unknown-dep"):
        evaluate_work_dag([DagNode("A", "PENDING", "build", ("MISSING",), ())])

    with pytest.raises(ConfigError, match="work-dag-unknown-dep") as exc_info:
        evaluate_work_dag([DagNode("A", "PENDING", "build", ("../secret\x1b[31m",), ())])
    assert "\x1b" not in exc_info.value.message


def test_evaluate_work_dag_deep_chain_no_recursion_error() -> None:
    count = 1100
    nodes = [
        DagNode(
            f"n{idx:04d}",
            "PENDING",
            "build",
            () if idx == 0 else (f"n{idx - 1:04d}",),
            (),
        )
        for idx in range(count)
    ]
    result = evaluate_work_dag(nodes)
    assert result.statuses["n0000"] == "READY"
    assert result.statuses[f"n{count - 1:04d}"] == "BLOCKED"


def test_glob_overlap_case_insensitive_on_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(os, "name", "nt")
    assert glob_matches_path("src/Foo.py", "src/foo.py")
    assert globs_lexically_overlap("src/Foo.py", "src/foo.py")


def test_evaluate_work_dag_defensively_validates_owns() -> None:
    with pytest.raises(ConfigError, match="work-owns-invalid"):
        evaluate_work_dag([DagNode("A", "PENDING", "build", (), ("../escape.py",))])
