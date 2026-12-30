"""Unit tests for baa.gates.markdown_dag (5-layer DAG, cycles, budgets, hygiene)."""

import os
import subprocess
from pathlib import Path

import pytest

from baa.core import (
    BaaConfig,
    BudgetsConfig,
    CampConfig,
    CapabilitiesConfig,
    CommandsConfig,
    DagConfig,
    ProtectedConfig,
    SafetyError,
    default_tracks_for_capabilities,
)
from baa.gates.markdown_dag import run_markdown_dag


def _cfg(
    *,
    enforce: bool = True,
    budgets: BudgetsConfig | None = None,
    capabilities: CapabilitiesConfig | None = None,
) -> BaaConfig:
    caps = capabilities or CapabilitiesConfig(specs=True, briefs=False, literature=False)
    return BaaConfig(
        version=2,
        budgets=budgets or BudgetsConfig(),
        dag=DagConfig(enforce=enforce),
        protected=ProtectedConfig(),
        camp=CampConfig(),
        commands=CommandsConfig(),
        capabilities=caps,
        tracks=default_tracks_for_capabilities(caps),
    )


def _init_git(root: Path) -> None:
    subprocess.run(["git", "init"], cwd=root, shell=False, check=True, capture_output=True)


def _write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _seed_valid_tree(root: Path) -> None:
    _init_git(root)
    _write(root, "README.md", "# App\nSee [AGENTS.md](AGENTS.md) and [app](src/app.py).\n")
    _write(root, "src/app.py", "pass\n")
    _write(
        root,
        "AGENTS.md",
        "# Agents\n"
        "[rules](goat/LAWS.md) [proc](goat/TRAIL.md) [terms](goat/LEGEND.md)\n",
    )
    _write(root, "goat/LAWS.md", "# Rules\n[terms](LEGEND.md) [std](craft/testing.md)\n")
    _write(
        root,
        "goat/TRAIL.md",
        "# Process\n[rules](LAWS.md) [terms](LEGEND.md) [std](craft/commit.md)\n",
    )
    _write(root, "goat/LEGEND.md", "# Terms\nPaths use `goat/map/adrs/`.\n")
    _write(root, "goat/craft/testing.md", "# Testing\n\n## When to Use\nNow.\n")
    _write(root, "goat/craft/commit.md", "# Commit\n\n## When to Use\nNow.\n")
    _write(root, "goat/map/rfcs/promoted/2026-12-01-idea.md", "# Idea\n")
    _write(root, "goat/map/rfcs/rejected/2026-12-02-nope.md", "# Nope\n")
    _write(root, "goat/map/rfcs/open/2026-12-24-draft.md", "# Draft\n")
    _write(
        root,
        "goat/map/adrs/2026-12-10-old.md",
        "# Old\n\n## Decision\nUse stdlib.\n\n[rfc](../rfcs/promoted/2026-12-01-idea.md)\n",
    )
    _write(
        root,
        "goat/map/adrs/2026-12-20-new.md",
        "# New\n\n## Decision\nUpgrade.\n\n[prev](2026-12-10-old.md)\n",
    )
    _write(
        root,
        "goat/map/specs/features/core/auth.md",
        "# Auth\n\n## Acceptance Criteria\nPass.\n\n"
        "[adr](../../../adrs/2026-12-20-new.md) [std](../../../../craft/testing.md)\n",
    )
    _write(
        root,
        "goat/map/specs/releases/v1-0.md",
        "# v1.0\n\n[auth](../features/core/auth.md) [adr](../../adrs/2026-12-20-new.md)\n",
    )
    _write(
        root,
        "goat/tracks/build/2026-12-24-auth/plan.md",
        "# Plan\n\n[spec](../../../map/specs/features/core/auth.md)\n"
        "[run](runs/20261224-1000_dev_a1b2.md)\n",
    )
    _write(
        root,
        "goat/tracks/build/2026-12-24-auth/runs/20261224-1000_dev_a1b2.md",
        "# Run\n",
    )
    # Template files starting with '_' are skipped from link/hygiene checks.
    _write(root, "goat/map/adrs/_template.md", "# Template\n[broken](missing.md)\n")


def test_markdown_dag_passes_valid_five_layer_tree(tmp_path: Path) -> None:
    _seed_valid_tree(tmp_path)
    result = run_markdown_dag(tmp_path, _cfg())
    assert result.id == "markdown-dag"
    assert result.status == "pass"
    assert result.findings == ()


def test_markdown_dag_catches_every_forbidden_edge(tmp_path: Path) -> None:
    _seed_valid_tree(tmp_path)
    # Leaf violation in LEGEND.md and craft/testing.md
    _write(tmp_path, "goat/LEGEND.md", "# Terms\n[bad](LAWS.md)\n")
    _write(tmp_path, "goat/craft/testing.md", "# Testing\n[bad](../LAWS.md)\n")
    # Upward link from ADR -> spec
    _write(
        tmp_path,
        "goat/map/adrs/2026-12-21-bad.md",
        "# Bad\n\n## Decision\nX.\n[spec](../specs/features/core/auth.md)\n",
    )
    # Newer date violation: old ADR -> new ADR
    _write(
        root=tmp_path,
        rel="goat/map/adrs/2026-12-05-older.md",
        text="# Older\n\n## Decision\nX.\n[newer](2026-12-20-new.md)\n",
    )
    # Spec -> RFC shortcut
    _write(
        tmp_path,
        "goat/map/specs/features/core/bad.md",
        "# Bad\n\n## Acceptance Criteria\nX.\n[rfc](../../../rfcs/promoted/2026-12-01-idea.md)\n",
    )
    # Link into quarantined rfcs/open/
    _write(
        tmp_path,
        "AGENTS.md",
        "# Agents\n[open](goat/map/rfcs/open/2026-12-24-draft.md)\n",
    )
    # Outbound link from quarantined rfcs/open/ to canonical doc
    _write(
        tmp_path,
        "goat/map/rfcs/open/2026-12-24-draft.md",
        "# Draft\n[rules](../../LAWS.md)\n",
    )
    # Inbound link from outside works/ into works/
    _write(
        tmp_path,
        "README.md",
        "# App\n[work](goat/tracks/build/2026-12-24-auth/plan.md)\n",
    )
    # Cross-work-item link
    _write(
        tmp_path,
        "goat/tracks/build/2026-12-24-other/plan.md",
        "# Other\n[auth](../2026-12-24-auth/plan.md)\n",
    )
    # Frozen promoted RFC linking out
    _write(
        tmp_path,
        "goat/map/rfcs/promoted/2026-12-01-idea.md",
        "# Idea\n[adr](../../adrs/2026-12-10-old.md)\n",
    )

    result = run_markdown_dag(tmp_path, _cfg())
    assert result.status == "fail"
    rules_by_path = {(f.path, f.rule) for f in result.findings}
    assert ("goat/LEGEND.md", "dag-forbidden-link") in rules_by_path
    assert ("goat/craft/testing.md", "dag-forbidden-link") in rules_by_path
    assert ("goat/map/adrs/2026-12-21-bad.md", "dag-forbidden-link") in rules_by_path
    assert ("goat/map/adrs/2026-12-05-older.md", "dag-adr-order") in rules_by_path
    assert ("goat/map/specs/features/core/bad.md", "dag-forbidden-link") in rules_by_path
    assert ("AGENTS.md", "dag-rfc-open-link") in rules_by_path
    assert ("goat/map/rfcs/open/2026-12-24-draft.md", "dag-forbidden-link") in rules_by_path
    assert ("README.md", "dag-tracks-inbound-link") in rules_by_path
    assert ("goat/tracks/build/2026-12-24-other/plan.md", "dag-forbidden-link") in rules_by_path
    assert ("goat/map/rfcs/promoted/2026-12-01-idea.md", "dag-forbidden-link") in rules_by_path


def test_markdown_dag_detects_cycles_between_feature_specs(tmp_path: Path) -> None:
    _init_git(tmp_path)
    _write(
        tmp_path,
        "goat/map/specs/features/a.md",
        "# A\n\n## Acceptance Criteria\nOk.\n[b](b.md)\n",
    )
    _write(
        tmp_path,
        "goat/map/specs/features/b.md",
        "# B\n\n## Acceptance Criteria\nOk.\n[a](a.md)\n",
    )

    enforced = run_markdown_dag(tmp_path, _cfg(enforce=True))
    assert enforced.status == "fail"
    assert any(f.rule == "dag-cycle" for f in enforced.findings)

    disabled = run_markdown_dag(tmp_path, _cfg(enforce=False))
    assert disabled.status == "pass"


def test_markdown_dag_checks_budgets_hygiene_anchors_fences_and_local_goat(
    tmp_path: Path,
) -> None:
    _init_git(tmp_path)
    (tmp_path / ".git" / "info" / "exclude").write_text("goat/\n", encoding="utf-8")
    _write(tmp_path, "AGENTS.md", "# A\n" + "line\n" * 6)
    _write(tmp_path, "goat/map/rfcs/open/2026-12-24-x.md", "- **Status:** open\n# X\n")
    _write(tmp_path, "goat/map/adrs/2026-12-24-x.md", "# ADR\n\n## Context\nNo decision.\n")
    _write(tmp_path, "goat/map/specs/features/x.md", "# Spec\n\n## Goal\nMissing AC.\n")
    _write(tmp_path, "notes.md", "# Notes\n[missing](nope.md)\n[anc](#nope)\n```py\nx = 1\n")

    result = run_markdown_dag(
        tmp_path,
        _cfg(budgets=BudgetsConfig(agents_max_lines=5, max_bytes=2000)),
    )
    assert result.status == "fail"
    rules = {f.rule for f in result.findings}
    assert "doc-budget-lines" in rules
    assert "rfc-status-line" in rules
    assert "adr-missing-section" in rules
    assert "spec-missing-section" in rules
    assert "broken-link" in rules
    assert "broken-anchor" in rules
    assert "unclosed-fence" in rules


def test_markdown_dag_allows_same_day_acyclic_adr_link(tmp_path: Path) -> None:
    _init_git(tmp_path)
    _write(tmp_path, "goat/map/adrs/2026-12-24-a.md", "# A\n\n## Decision\nBase.\n")
    _write(
        tmp_path,
        "goat/map/adrs/2026-12-24-b.md",
        "# B\n\n## Decision\nBuilds on A.\n\n[a](2026-12-24-a.md)\n",
    )

    result = run_markdown_dag(tmp_path, _cfg())
    assert result.status == "pass"
    assert result.findings == ()


def test_markdown_dag_rejects_same_day_cyclic_adr_links(tmp_path: Path) -> None:
    _init_git(tmp_path)
    _write(
        tmp_path,
        "goat/map/adrs/2026-12-24-a.md",
        "# A\n\n## Decision\nSee B.\n\n[b](2026-12-24-b.md)\n",
    )
    _write(
        tmp_path,
        "goat/map/adrs/2026-12-24-b.md",
        "# B\n\n## Decision\nSee A.\n\n[a](2026-12-24-a.md)\n",
    )

    result = run_markdown_dag(tmp_path, _cfg())
    assert result.status == "fail"
    rules = {f.rule for f in result.findings}
    assert "dag-cycle" in rules
    assert "dag-adr-order" not in rules


def test_markdown_dag_errors_on_non_git_dir(tmp_path: Path) -> None:
    result = run_markdown_dag(tmp_path, _cfg())
    assert result.status == "error"
    assert result.findings[0].rule == "markdown-dag-error"


def _seed_valid_lab_tree(root: Path) -> None:
    _init_git(root)
    _write(root, "README.md", "# Lab\nSee [AGENTS.md](AGENTS.md).\n")
    _write(
        root,
        "AGENTS.md",
        "# Agents\n"
        "[rules](goat/LAWS.md) [proc](goat/TRAIL.md) [terms](goat/LEGEND.md)\n",
    )
    _write(root, "goat/LAWS.md", "# Rules\n[terms](LEGEND.md) [std](craft/methods.md)\n")
    _write(root, "goat/TRAIL.md", "# Process\n[rules](LAWS.md) [terms](LEGEND.md)\n")
    _write(root, "goat/LEGEND.md", "# Terms\n")
    _write(root, "goat/craft/methods.md", "# Methods\n")
    _write(root, "goat/map/rfcs/promoted/2026-12-01-idea.md", "# Idea\n")
    _write(
        root,
        "literature/findings/smith2025.md",
        "# Smith 2025\n\n## Key Numbers & Claims\n95% accuracy.\n",
    )
    _write(
        root,
        "literature/surveys/baseline.md",
        "# Survey\n\n[paper](../findings/smith2025.md)\n",
    )
    _write(
        root,
        "literature/surveys/overview.md",
        "# Overview Survey\n\n[baseline](baseline.md)\n",
    )
    _write(
        root,
        "goat/map/adrs/2026-12-10-model.md",
        "# Model ADR\n\n## Decision\nUse transformer.\n\n"
        "[survey](../../../literature/surveys/baseline.md) "
        "[paper](../../../literature/findings/smith2025.md) "
        "[rfc](../rfcs/promoted/2026-12-01-idea.md)\n",
    )
    _write(
        root,
        "goat/map/briefs/problem-statement.md",
        "# Problem Statement\n\nMeasure generalization.\n",
    )
    _write(
        root,
        "goat/map/briefs/hypotheses.md",
        "# Hypotheses\n\n## Hypotheses & Kill Criteria\nKill if acc < 0.8.\n",
    )
    _write(
        root,
        "goat/map/briefs/research-questions.md",
        "# Research Questions\n\n"
        "[problem](problem-statement.md) [hypotheses](hypotheses.md)\n",
    )
    _write(
        root,
        "goat/map/briefs/methodology.md",
        "# Methodology\n\n"
        "[rqs](research-questions.md) "
        "[adr](../adrs/2026-12-10-model.md) "
        "[survey](../../../literature/surveys/overview.md) "
        "[paper](../../../literature/findings/smith2025.md) "
        "[std](../../craft/methods.md)\n",
    )
    _write(
        root,
        "goat/tracks/lab/01-exp/plan.md",
        "# Exp\n\n[brief](../../../map/briefs/methodology.md) "
        "[adr](../../../map/adrs/2026-12-10-model.md) "
        "[survey](../../../../literature/surveys/baseline.md) "
        "[paper](../../../../literature/findings/smith2025.md) "
        "[std](../../../craft/methods.md) "
        "[run](runs/01.md)\n",
    )
    _write(root, "goat/tracks/lab/01-exp/runs/01.md", "# Run\n")
    # Templates and literature/archive/ markdown are skipped.
    _write(root, "goat/map/briefs/_template.md", "# Template\n")
    _write(root, "literature/findings/_template.md", "# Template\n")
    _write(root, "literature/archive/notes.md", "# Ignored\n[broken](missing.md)\n")


def test_markdown_dag_research_capabilities_valid_tree(tmp_path: Path) -> None:
    _seed_valid_lab_tree(tmp_path)
    research_caps = CapabilitiesConfig(specs=False, briefs=True, literature=True)
    result = run_markdown_dag(tmp_path, _cfg(capabilities=research_caps))
    assert result.status == "pass"
    assert result.findings == ()


def test_markdown_dag_research_rules_and_refs_pdf_link(tmp_path: Path) -> None:
    _seed_valid_lab_tree(tmp_path)
    _write(tmp_path, "literature/archive/smith2025.pdf", "%PDF-1.7\n")
    # LIT_FINDING strict 0-link leaf
    _write(
        tmp_path,
        "literature/findings/bad-leaf.md",
        "# Bad\n\n## Key Numbers & Claims\n1.\n[other](smith2025.md)\n",
    )
    # Missing required lab sections (subfolder brief group and paper note)
    _write(
        tmp_path,
        "goat/map/briefs/missing-hyp/problem-statement.md",
        "# Problem\n\nNone.\n",
    )
    _write(
        tmp_path,
        "goat/map/briefs/missing-hyp/methodology.md",
        "# Methodology\n\nNone.\n",
    )
    _write(tmp_path, "literature/findings/no-sec.md", "# Paper\n\n## Summary\nNone.\n")
    # Forbidden lab edges
    _write(
        tmp_path,
        "goat/map/briefs/bad-edge.md",
        "# B\n\n## Hypotheses & Kill Criteria\nX.\n[rfc](../rfcs/promoted/2026-12-01-idea.md)\n",
    )
    _write(
        tmp_path,
        "goat/map/adrs/2026-12-11-bad.md",
        "# A\n\n## Decision\nX.\n[b](../briefs/methodology.md)\n",
    )
    _write(
        tmp_path,
        "literature/surveys/bad.md",
        "# S\n\n[b](../../goat/map/briefs/methodology.md)\n",
    )
    # Direct link into literature/archive/
    _write(
        tmp_path,
        "literature/surveys/pdf-link.md",
        "# S\n\n[pdf](../archive/smith2025.pdf)\n",
    )
    # Cross-work-item link between lab and deliver
    _write(
        tmp_path,
        "goat/tracks/deliver/01-ship/plan.md",
        "# Ship\n\n[exp](../../lab/01-exp/plan.md)\n",
    )

    research_caps = CapabilitiesConfig(specs=False, briefs=True, literature=True)
    lab_result = run_markdown_dag(tmp_path, _cfg(capabilities=research_caps))
    assert lab_result.status == "fail"
    rules_by_path = {(f.path, f.rule) for f in lab_result.findings}
    assert ("literature/findings/bad-leaf.md", "dag-forbidden-link") in rules_by_path
    assert ("goat/map/briefs/missing-hyp", "brief-missing-section") in rules_by_path
    assert ("literature/findings/no-sec.md", "finding-missing-section") in rules_by_path
    assert ("goat/map/briefs/bad-edge.md", "dag-forbidden-link") in rules_by_path
    assert ("goat/map/adrs/2026-12-11-bad.md", "dag-forbidden-link") in rules_by_path
    assert ("literature/surveys/bad.md", "dag-forbidden-link") in rules_by_path
    assert ("literature/surveys/pdf-link.md", "dag-lit-archive-link") in rules_by_path
    assert ("goat/tracks/deliver/01-ship/plan.md", "dag-forbidden-link") in rules_by_path

    # specs-only also forbids literature/archive/ links, without enforcing research sections.
    prod_result = run_markdown_dag(tmp_path, _cfg())
    prod_rules = {(f.path, f.rule) for f in prod_result.findings}
    assert ("literature/surveys/pdf-link.md", "dag-lit-archive-link") in prod_rules
    assert ("goat/map/briefs/missing-hyp", "brief-missing-section") not in prod_rules
    assert ("literature/findings/no-sec.md", "finding-missing-section") not in prod_rules


def test_markdown_dag_lab_brief_groups_and_cycles(tmp_path: Path) -> None:
    _init_git(tmp_path)
    # Root brief files missing Hypotheses & Kill Criteria fail on goat/map/briefs.
    _write(tmp_path, "goat/map/briefs/problem-statement.md", "# Problem\n")
    _write(tmp_path, "goat/map/briefs/methodology.md", "# Methodology\n")
    research_caps = CapabilitiesConfig(specs=False, briefs=True, literature=True)
    root_missing = run_markdown_dag(tmp_path, _cfg(capabilities=research_caps))
    assert root_missing.status == "fail"
    assert ("goat/map/briefs", "brief-missing-section") in {
        (f.path, f.rule) for f in root_missing.findings
    }

    # Multi-study subfolders are validated independently.
    _write(
        tmp_path,
        "goat/map/briefs/hypotheses.md",
        "# H\n\n## Hypotheses & Kill Criteria\nH1\n",
    )
    _write(tmp_path, "goat/map/briefs/study-a/problem-statement.md", "# A\n")
    _write(
        tmp_path,
        "goat/map/briefs/study-a/hypotheses.md",
        "# A H\n\n## Hypotheses & Kill Criteria\nH1\n",
    )
    _write(tmp_path, "goat/map/briefs/study-b/problem-statement.md", "# B\n")
    _write(tmp_path, "goat/map/briefs/study-b/methodology.md", "# B Method\n")
    multi_result = run_markdown_dag(tmp_path, _cfg(capabilities=research_caps))
    assert multi_result.status == "fail"
    multi_rules = {(f.path, f.rule) for f in multi_result.findings}
    assert ("goat/map/briefs/study-b", "brief-missing-section") in multi_rules
    assert ("goat/map/briefs/study-a", "brief-missing-section") not in multi_rules
    assert ("goat/map/briefs", "brief-missing-section") not in multi_rules

    # Directed cycles inside BRIEF and LIT_SURVEY are rejected.
    _write(tmp_path, "goat/map/briefs/a.md", "# A\n\n[b](b.md)\n")
    _write(tmp_path, "goat/map/briefs/b.md", "# B\n\n[a](a.md)\n")
    _write(tmp_path, "literature/surveys/s1.md", "# S1\n\n[s2](s2.md)\n")
    _write(tmp_path, "literature/surveys/s2.md", "# S2\n\n[s1](s1.md)\n")
    cycle_result = run_markdown_dag(tmp_path, _cfg(capabilities=research_caps))
    assert cycle_result.status == "fail"
    cycle_paths = {f.path for f in cycle_result.findings if f.rule == "dag-cycle"}
    assert cycle_paths & {"goat/map/briefs/a.md", "goat/map/briefs/b.md"}
    assert cycle_paths & {"literature/surveys/s1.md", "literature/surveys/s2.md"}


def test_markdown_dag_enforces_local_goat_core_docs_and_budgets(tmp_path: Path) -> None:
    _init_git(tmp_path)
    (tmp_path / ".git" / "info" / "exclude").write_text("goat/\n", encoding="utf-8")
    _write(tmp_path, "goat/LAWS.md", "# Rules\n[terms](LEGEND.md) [std](craft/commit.md)\n")
    _write(tmp_path, "goat/TRAIL.md", "# Process\n[rules](LAWS.md) [terms](LEGEND.md)\n")
    _write(tmp_path, "goat/LEGEND.md", "# Terms\n")
    _write(tmp_path, "goat/craft/commit.md", "# Commit\n")

    passed = run_markdown_dag(tmp_path, _cfg())
    assert passed.status == "pass"
    assert passed.findings == ()

    _write(tmp_path, "goat/LEGEND.md", "# Terms\n[bad](LAWS.md)\n" + "line\n" * 6)
    failed = run_markdown_dag(
        tmp_path,
        _cfg(budgets=BudgetsConfig(legend_max_lines=5, max_bytes=2000)),
    )
    assert failed.status == "fail"
    rules = {(f.path, f.rule) for f in failed.findings}
    assert ("goat/LEGEND.md", "dag-forbidden-link") in rules
    assert ("goat/LEGEND.md", "doc-budget-lines") in rules


def test_markdown_dag_resolves_root_relative_links_safely(tmp_path: Path) -> None:
    _seed_valid_tree(tmp_path)
    _write(
        tmp_path,
        "docs/guide.md",
        "# Guide\n\n[readme](/README.md) [app](/src/app.py)\n",
    )
    passed = run_markdown_dag(tmp_path, _cfg())
    assert passed.status == "pass"
    assert passed.findings == ()

    _write(
        tmp_path,
        "docs/bad.md",
        "# Bad\n\n"
        "[open](/goat/map/rfcs/open/2026-12-24-draft.md)\n"
        "[escape](/../../etc/passwd)\n",
    )
    failed = run_markdown_dag(tmp_path, _cfg())
    assert failed.status == "fail"
    rules = {(f.path, f.rule) for f in failed.findings}
    assert ("docs/bad.md", "dag-rfc-open-link") in rules
    assert ("docs/bad.md", "broken-link") in rules


def test_markdown_dag_quarantines_rfcs_threads(tmp_path: Path) -> None:
    _seed_valid_tree(tmp_path)
    _write(
        tmp_path,
        "goat/map/rfcs/threads/2026-12-28-topic-a.md",
        "# Topic A\n\nSee [Topic B](2026-12-28-topic-b.md).\n",
    )
    _write(
        tmp_path,
        "goat/map/rfcs/threads/2026-12-28-topic-b.md",
        "# Topic B\n\nOpen notes.\n",
    )
    _write(
        tmp_path,
        "goat/map/rfcs/open/2026-12-28-idea.md",
        "# Idea\n\nOrigin: [Topic A](../threads/2026-12-28-topic-a.md).\n",
    )
    passed = run_markdown_dag(tmp_path, _cfg())
    assert passed.status == "pass"
    assert passed.findings == ()

    # Canonical inbound link -> dag-rfc-thread-link
    _write(
        tmp_path,
        "AGENTS.md",
        "# Agents\n[thread](goat/map/rfcs/threads/2026-12-28-topic-a.md)\n",
    )
    # Thread -> canonical doc -> dag-forbidden-link
    # Thread -> rfcs/open/ -> dag-rfc-open-link
    # Status line in thread -> rfc-status-line
    _write(
        tmp_path,
        "goat/map/rfcs/threads/2026-12-28-bad.md",
        "- **Status:** draft\n# Bad\n"
        "[rules](../../LAWS.md)\n"
        "[open](../open/2026-12-28-idea.md)\n",
    )
    failed = run_markdown_dag(tmp_path, _cfg())
    assert failed.status == "fail"
    rules = {(f.path, f.rule) for f in failed.findings}
    assert ("AGENTS.md", "dag-rfc-thread-link") in rules
    assert ("goat/map/rfcs/threads/2026-12-28-bad.md", "dag-forbidden-link") in rules
    assert ("goat/map/rfcs/threads/2026-12-28-bad.md", "dag-rfc-open-link") in rules
    assert ("goat/map/rfcs/threads/2026-12-28-bad.md", "rfc-status-line") in rules


def test_markdown_dag_flags_case_mismatched_links(tmp_path: Path) -> None:
    _seed_valid_tree(tmp_path)
    _write(
        tmp_path,
        "README.md",
        "# App\n"
        "[open](goat/map/rfcs/OPEN/2026-12-24-draft.md)\n"
        "[app](src/APP.py)\n",
    )
    result = run_markdown_dag(tmp_path, _cfg())
    assert result.status == "fail"
    broken = [
        f for f in result.findings if f.path == "README.md" and f.rule == "broken-link"
    ]
    assert len(broken) == 2
    if os.name == "nt":
        assert any("Case-mismatched" in f.message for f in broken)
        rules = {(f.path, f.rule) for f in result.findings}
        assert ("README.md", "dag-rfc-open-link") in rules


def test_markdown_dag_rnd_allows_specs_briefs_and_literature_together(tmp_path: Path) -> None:
    _init_git(tmp_path)
    _write(
        tmp_path,
        "goat/map/specs/features/core/flight.md",
        "# Flight Spec\n\n## Acceptance Criteria\nStable.\n",
    )
    _write(
        tmp_path,
        "goat/map/briefs/foundations/overview.md",
        "# Overview\n\n## Hypotheses & Kill Criteria\nH1.\n\n"
        "[spec](../../specs/features/core/flight.md)\n"
        "[paper](../../../../literature/findings/he2026.md)\n",
    )
    _write(
        tmp_path,
        "literature/findings/he2026.md",
        "# He 2026\n\n## Key Numbers & Claims\n10 Hz.\n",
    )
    _write(
        tmp_path,
        "goat/tracks/lab/exp1/plan.md",
        "# Exp\n\n[spec](../../../map/specs/features/core/flight.md) "
        "[brief](../../../map/briefs/foundations/overview.md)\n",
    )
    all_cfg = _cfg(capabilities=CapabilitiesConfig(specs=True, briefs=True, literature=True))
    assert run_markdown_dag(tmp_path, all_cfg).status == "pass"

    # Capability-gated hygiene: specs=False skips spec-missing-section while checking briefs.
    _write(tmp_path, "goat/map/specs/features/core/incomplete.md", "# Draft Spec\n")
    no_specs_caps = CapabilitiesConfig(specs=False, briefs=True, literature=True)
    lab_res = run_markdown_dag(tmp_path, _cfg(capabilities=no_specs_caps))
    lab_rules = {(f.path, f.rule) for f in lab_res.findings}
    assert ("goat/map/specs/features/core/incomplete.md", "spec-missing-section") not in lab_rules

    all_res = run_markdown_dag(tmp_path, all_cfg)
    all_rules = {(f.path, f.rule) for f in all_res.findings}
    assert ("goat/map/specs/features/core/incomplete.md", "spec-missing-section") in all_rules


def test_markdown_dag_skips_vanished_doc_and_errors_on_utf16(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import baa.gates.markdown_dag as md_mod

    _seed_valid_tree(tmp_path)
    _write(tmp_path, "docs/vanish.md", "# Gone\n")
    real_read_text = md_mod.read_text_utf8

    def fake_read_vanish(
        path: Path,
        *,
        root: Path | None = None,
        allow_bom: bool = False,
        refuse_hardlink: bool = False,
    ) -> str:
        if path.name == "vanish.md":
            path.unlink(missing_ok=True)
            raise SafetyError("vanished") from FileNotFoundError("deleted")
        return real_read_text(
            path, root=root, allow_bom=allow_bom, refuse_hardlink=refuse_hardlink
        )

    monkeypatch.setattr(md_mod, "read_text_utf8", fake_read_vanish)
    assert run_markdown_dag(tmp_path, _cfg()).status == "pass"

    monkeypatch.setattr(md_mod, "read_text_utf8", real_read_text)
    bad = tmp_path / "docs" / "utf16.md"
    bad.parent.mkdir(parents=True, exist_ok=True)
    bad.write_bytes(b"\xff\xfe" + "# Bad\n".encode("utf-16-le"))
    res_err = run_markdown_dag(tmp_path, _cfg())
    assert res_err.status == "error"
    assert res_err.findings[0].rule == "markdown-dag-error"
