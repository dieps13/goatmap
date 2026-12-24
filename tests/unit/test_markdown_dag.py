"""Unit tests for vibe.gates.markdown_dag (5-layer DAG, cycles, budgets, hygiene)."""

import subprocess
from pathlib import Path

from vibe.core import (
    BudgetsConfig,
    CommandsConfig,
    DagConfig,
    ProfileName,
    ProtectedConfig,
    TmpConfig,
    VibeConfig,
    default_works_for_profile,
)
from vibe.gates.markdown_dag import run_markdown_dag


def _cfg(
    *,
    enforce: bool = True,
    budgets: BudgetsConfig | None = None,
    profile: ProfileName = "prod",
) -> VibeConfig:
    return VibeConfig(
        version=2,
        budgets=budgets or BudgetsConfig(),
        dag=DagConfig(enforce=enforce),
        protected=ProtectedConfig(),
        tmp=TmpConfig(),
        commands=CommandsConfig(),
        profile=profile,
        works=default_works_for_profile(profile),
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
        "[rules](vibe/RULES.md) [proc](vibe/PROCESS.md) [terms](vibe/TERMS.md)\n",
    )
    _write(root, "vibe/RULES.md", "# Rules\n[terms](TERMS.md) [std](docs/stds/testing.md)\n")
    _write(
        root,
        "vibe/PROCESS.md",
        "# Process\n[rules](RULES.md) [terms](TERMS.md) [std](docs/stds/commit.md)\n",
    )
    _write(root, "vibe/TERMS.md", "# Terms\nPaths use `vibe/docs/adrs/`.\n")
    _write(root, "vibe/docs/stds/testing.md", "# Testing\n\n## When to Use\nNow.\n")
    _write(root, "vibe/docs/stds/commit.md", "# Commit\n\n## When to Use\nNow.\n")
    _write(root, "vibe/docs/rfcs/promoted/2026-12-01-idea.md", "# Idea\n")
    _write(root, "vibe/docs/rfcs/rejected/2026-12-02-nope.md", "# Nope\n")
    _write(root, "vibe/docs/rfcs/open/2026-12-24-draft.md", "# Draft\n")
    _write(
        root,
        "vibe/docs/adrs/2026-12-10-old.md",
        "# Old\n\n## Decision\nUse stdlib.\n\n[rfc](../rfcs/promoted/2026-12-01-idea.md)\n",
    )
    _write(
        root,
        "vibe/docs/adrs/2026-12-20-new.md",
        "# New\n\n## Decision\nUpgrade.\n\n[prev](2026-12-10-old.md)\n",
    )
    _write(
        root,
        "vibe/docs/specs/features/core/auth.md",
        "# Auth\n\n## Acceptance Criteria\nPass.\n\n"
        "[adr](../../../adrs/2026-12-20-new.md) [std](../../../stds/testing.md)\n",
    )
    _write(
        root,
        "vibe/docs/specs/releases/v1-0.md",
        "# v1.0\n\n[auth](../features/core/auth.md) [adr](../../adrs/2026-12-20-new.md)\n",
    )
    _write(
        root,
        "vibe/works/build/2026-12-24-auth/plan.md",
        "# Plan\n\n[spec](../../../docs/specs/features/core/auth.md)\n"
        "[run](runs/20261224-1000_dev_a1b2.md)\n",
    )
    _write(
        root,
        "vibe/works/build/2026-12-24-auth/runs/20261224-1000_dev_a1b2.md",
        "# Run\n",
    )
    # Template files starting with '_' are skipped from link/hygiene checks.
    _write(root, "vibe/docs/adrs/_template.md", "# Template\n[broken](missing.md)\n")


def test_markdown_dag_passes_valid_five_layer_tree(tmp_path: Path) -> None:
    _seed_valid_tree(tmp_path)
    result = run_markdown_dag(tmp_path, _cfg())
    assert result.id == "markdown-dag"
    assert result.status == "pass"
    assert result.findings == ()


def test_markdown_dag_catches_every_forbidden_edge(tmp_path: Path) -> None:
    _seed_valid_tree(tmp_path)
    # Leaf violation in TERMS.md
    _write(tmp_path, "vibe/TERMS.md", "# Terms\n[bad](RULES.md)\n")
    # Upward link from ADR -> spec
    _write(
        tmp_path,
        "vibe/docs/adrs/2026-12-21-bad.md",
        "# Bad\n\n## Decision\nX.\n[spec](../specs/features/core/auth.md)\n",
    )
    # Newer date violation: old ADR -> new ADR
    _write(
        root=tmp_path,
        rel="vibe/docs/adrs/2026-12-05-older.md",
        text="# Older\n\n## Decision\nX.\n[newer](2026-12-20-new.md)\n",
    )
    # Spec -> RFC shortcut
    _write(
        tmp_path,
        "vibe/docs/specs/features/core/bad.md",
        "# Bad\n\n## Acceptance Criteria\nX.\n[rfc](../../../rfcs/promoted/2026-12-01-idea.md)\n",
    )
    # Link into quarantined rfcs/open/
    _write(
        tmp_path,
        "AGENTS.md",
        "# Agents\n[open](vibe/docs/rfcs/open/2026-12-24-draft.md)\n",
    )
    # Outbound link from quarantined rfcs/open/ to canonical doc
    _write(
        tmp_path,
        "vibe/docs/rfcs/open/2026-12-24-draft.md",
        "# Draft\n[rules](../../RULES.md)\n",
    )
    # Inbound link from outside works/ into works/
    _write(
        tmp_path,
        "README.md",
        "# App\n[work](vibe/works/build/2026-12-24-auth/plan.md)\n",
    )
    # Cross-work-item link
    _write(
        tmp_path,
        "vibe/works/build/2026-12-24-other/plan.md",
        "# Other\n[auth](../2026-12-24-auth/plan.md)\n",
    )
    # Frozen promoted RFC linking out
    _write(
        tmp_path,
        "vibe/docs/rfcs/promoted/2026-12-01-idea.md",
        "# Idea\n[adr](../../adrs/2026-12-10-old.md)\n",
    )

    result = run_markdown_dag(tmp_path, _cfg())
    assert result.status == "fail"
    rules_by_path = {(f.path, f.rule) for f in result.findings}
    assert ("vibe/TERMS.md", "dag-forbidden-link") in rules_by_path
    assert ("vibe/docs/adrs/2026-12-21-bad.md", "dag-forbidden-link") in rules_by_path
    assert ("vibe/docs/adrs/2026-12-05-older.md", "dag-adr-order") in rules_by_path
    assert ("vibe/docs/specs/features/core/bad.md", "dag-forbidden-link") in rules_by_path
    assert ("AGENTS.md", "dag-rfc-open-link") in rules_by_path
    assert ("vibe/docs/rfcs/open/2026-12-24-draft.md", "dag-forbidden-link") in rules_by_path
    assert ("README.md", "dag-works-inbound-link") in rules_by_path
    assert ("vibe/works/build/2026-12-24-other/plan.md", "dag-forbidden-link") in rules_by_path
    assert ("vibe/docs/rfcs/promoted/2026-12-01-idea.md", "dag-forbidden-link") in rules_by_path


def test_markdown_dag_detects_cycles_between_feature_specs(tmp_path: Path) -> None:
    _init_git(tmp_path)
    _write(
        tmp_path,
        "vibe/docs/specs/features/a.md",
        "# A\n\n## Acceptance Criteria\nOk.\n[b](b.md)\n",
    )
    _write(
        tmp_path,
        "vibe/docs/specs/features/b.md",
        "# B\n\n## Acceptance Criteria\nOk.\n[a](a.md)\n",
    )

    enforced = run_markdown_dag(tmp_path, _cfg(enforce=True))
    assert enforced.status == "fail"
    assert any(f.rule == "dag-cycle" for f in enforced.findings)

    disabled = run_markdown_dag(tmp_path, _cfg(enforce=False))
    assert disabled.status == "pass"


def test_markdown_dag_checks_budgets_hygiene_anchors_fences_and_local_vibe(
    tmp_path: Path,
) -> None:
    _init_git(tmp_path)
    (tmp_path / ".git" / "info" / "exclude").write_text("vibe/\n", encoding="utf-8")
    _write(tmp_path, "AGENTS.md", "# A\n" + "line\n" * 6)
    _write(tmp_path, "vibe/docs/rfcs/open/2026-12-24-x.md", "- **Status:** open\n# X\n")
    _write(tmp_path, "vibe/docs/adrs/2026-12-24-x.md", "# ADR\n\n## Context\nNo decision.\n")
    _write(tmp_path, "vibe/docs/specs/features/x.md", "# Spec\n\n## Goal\nMissing AC.\n")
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
    _write(tmp_path, "vibe/docs/adrs/2026-12-24-a.md", "# A\n\n## Decision\nBase.\n")
    _write(
        tmp_path,
        "vibe/docs/adrs/2026-12-24-b.md",
        "# B\n\n## Decision\nBuilds on A.\n\n[a](2026-12-24-a.md)\n",
    )

    result = run_markdown_dag(tmp_path, _cfg())
    assert result.status == "pass"
    assert result.findings == ()


def test_markdown_dag_rejects_same_day_cyclic_adr_links(tmp_path: Path) -> None:
    _init_git(tmp_path)
    _write(
        tmp_path,
        "vibe/docs/adrs/2026-12-24-a.md",
        "# A\n\n## Decision\nSee B.\n\n[b](2026-12-24-b.md)\n",
    )
    _write(
        tmp_path,
        "vibe/docs/adrs/2026-12-24-b.md",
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
        "[rules](vibe/RULES.md) [proc](vibe/PROCESS.md) [terms](vibe/TERMS.md)\n",
    )
    _write(root, "vibe/RULES.md", "# Rules\n[terms](TERMS.md) [std](docs/stds/methods.md)\n")
    _write(root, "vibe/PROCESS.md", "# Process\n[rules](RULES.md) [terms](TERMS.md)\n")
    _write(root, "vibe/TERMS.md", "# Terms\n")
    _write(root, "vibe/docs/stds/methods.md", "# Methods\n")
    _write(root, "vibe/docs/rfcs/promoted/2026-12-01-idea.md", "# Idea\n")
    _write(
        root,
        "vibe/docs/lit/papers/smith2025.md",
        "# Smith 2025\n\n## Key Numbers & Claims\n95% accuracy.\n",
    )
    _write(
        root,
        "vibe/docs/lit/surveys/baseline.md",
        "# Survey\n\n[paper](../papers/smith2025.md)\n",
    )
    _write(
        root,
        "vibe/docs/lit/surveys/overview.md",
        "# Overview Survey\n\n[baseline](baseline.md)\n",
    )
    _write(
        root,
        "vibe/docs/adrs/2026-12-10-model.md",
        "# Model ADR\n\n## Decision\nUse transformer.\n\n"
        "[survey](../lit/surveys/baseline.md) "
        "[paper](../lit/papers/smith2025.md) "
        "[rfc](../rfcs/promoted/2026-12-01-idea.md)\n",
    )
    _write(
        root,
        "vibe/docs/protocol/problem-statement.md",
        "# Problem Statement\n\nMeasure generalization.\n",
    )
    _write(
        root,
        "vibe/docs/protocol/hypotheses.md",
        "# Hypotheses\n\n## Hypotheses & Kill Criteria\nKill if acc < 0.8.\n",
    )
    _write(
        root,
        "vibe/docs/protocol/research-questions.md",
        "# Research Questions\n\n"
        "[problem](problem-statement.md) [hypotheses](hypotheses.md)\n",
    )
    _write(
        root,
        "vibe/docs/protocol/methodology.md",
        "# Methodology\n\n"
        "[rqs](research-questions.md) "
        "[adr](../adrs/2026-12-10-model.md) "
        "[survey](../lit/surveys/overview.md) "
        "[paper](../lit/papers/smith2025.md) "
        "[std](../stds/methods.md)\n",
    )
    _write(
        root,
        "vibe/works/lab/01-exp/plan.md",
        "# Exp\n\n[protocol](../../../docs/protocol/methodology.md) "
        "[adr](../../../docs/adrs/2026-12-10-model.md) "
        "[survey](../../../docs/lit/surveys/baseline.md) "
        "[paper](../../../docs/lit/papers/smith2025.md) "
        "[std](../../../docs/stds/methods.md) "
        "[run](runs/01.md)\n",
    )
    _write(root, "vibe/works/lab/01-exp/runs/01.md", "# Run\n")
    # Templates and vibe/refs/pdfs/ markdown are skipped.
    _write(root, "vibe/docs/protocol/_template.md", "# Template\n")
    _write(root, "vibe/docs/lit/papers/_template.md", "# Template\n")
    _write(root, "vibe/refs/pdfs/notes.md", "# Ignored\n[broken](missing.md)\n")


def test_markdown_dag_lab_profile_valid_tree(tmp_path: Path) -> None:
    _seed_valid_lab_tree(tmp_path)
    result = run_markdown_dag(tmp_path, _cfg(profile="lab"))
    assert result.status == "pass"
    assert result.findings == ()


def test_markdown_dag_lab_profile_rules_and_refs_pdf_link(tmp_path: Path) -> None:
    _seed_valid_lab_tree(tmp_path)
    _write(tmp_path, "vibe/refs/pdfs/smith2025.pdf", "%PDF-1.7\n")
    # LIT_PAPER strict 0-link leaf
    _write(
        tmp_path,
        "vibe/docs/lit/papers/bad-leaf.md",
        "# Bad\n\n## Key Numbers & Claims\n1.\n[other](smith2025.md)\n",
    )
    # Missing required lab sections (subfolder protocol group and paper note)
    _write(
        tmp_path,
        "vibe/docs/protocol/missing-hyp/problem-statement.md",
        "# Problem\n\nNone.\n",
    )
    _write(
        tmp_path,
        "vibe/docs/protocol/missing-hyp/methodology.md",
        "# Methodology\n\nNone.\n",
    )
    _write(tmp_path, "vibe/docs/lit/papers/no-sec.md", "# Paper\n\n## Summary\nNone.\n")
    # Forbidden lab edges
    _write(
        tmp_path,
        "vibe/docs/protocol/bad-edge.md",
        "# P\n\n## Hypotheses & Kill Criteria\nX.\n[rfc](../rfcs/promoted/2026-12-01-idea.md)\n",
    )
    _write(
        tmp_path,
        "vibe/docs/adrs/2026-12-11-bad.md",
        "# A\n\n## Decision\nX.\n[p](../protocol/methodology.md)\n",
    )
    _write(
        tmp_path,
        "vibe/docs/lit/surveys/bad.md",
        "# S\n\n[p](../../protocol/methodology.md)\n",
    )
    # Direct link into vibe/refs/pdfs/
    _write(
        tmp_path,
        "vibe/docs/lit/surveys/pdf-link.md",
        "# S\n\n[pdf](../../../refs/pdfs/smith2025.pdf)\n",
    )
    # Cross-work-item link between lab and deliver
    _write(
        tmp_path,
        "vibe/works/deliver/01-ship/plan.md",
        "# Ship\n\n[exp](../../lab/01-exp/plan.md)\n",
    )

    lab_result = run_markdown_dag(tmp_path, _cfg(profile="lab"))
    assert lab_result.status == "fail"
    rules_by_path = {(f.path, f.rule) for f in lab_result.findings}
    assert ("vibe/docs/lit/papers/bad-leaf.md", "dag-forbidden-link") in rules_by_path
    assert ("vibe/docs/protocol/missing-hyp", "protocol-missing-section") in rules_by_path
    assert ("vibe/docs/lit/papers/no-sec.md", "lit-missing-section") in rules_by_path
    assert ("vibe/docs/protocol/bad-edge.md", "dag-forbidden-link") in rules_by_path
    assert ("vibe/docs/adrs/2026-12-11-bad.md", "dag-forbidden-link") in rules_by_path
    assert ("vibe/docs/lit/surveys/bad.md", "dag-forbidden-link") in rules_by_path
    assert ("vibe/docs/lit/surveys/pdf-link.md", "dag-refs-pdf-link") in rules_by_path
    assert ("vibe/works/deliver/01-ship/plan.md", "dag-forbidden-link") in rules_by_path

    # Prod profile also forbids vibe/refs/pdfs/ links, without enforcing lab sections.
    prod_result = run_markdown_dag(tmp_path, _cfg(profile="prod"))
    prod_rules = {(f.path, f.rule) for f in prod_result.findings}
    assert ("vibe/docs/lit/surveys/pdf-link.md", "dag-refs-pdf-link") in prod_rules
    assert ("vibe/docs/protocol/missing-hyp", "protocol-missing-section") not in prod_rules
    assert ("vibe/docs/lit/papers/no-sec.md", "lit-missing-section") not in prod_rules


def test_markdown_dag_lab_protocol_groups_and_cycles(tmp_path: Path) -> None:
    _init_git(tmp_path)
    # Root protocol files missing Hypotheses & Kill Criteria fail on vibe/docs/protocol.
    _write(tmp_path, "vibe/docs/protocol/problem-statement.md", "# Problem\n")
    _write(tmp_path, "vibe/docs/protocol/methodology.md", "# Methodology\n")
    root_missing = run_markdown_dag(tmp_path, _cfg(profile="lab"))
    assert root_missing.status == "fail"
    assert ("vibe/docs/protocol", "protocol-missing-section") in {
        (f.path, f.rule) for f in root_missing.findings
    }

    # Multi-study subfolders are validated independently.
    _write(
        tmp_path,
        "vibe/docs/protocol/hypotheses.md",
        "# H\n\n## Hypotheses & Kill Criteria\nH1\n",
    )
    _write(tmp_path, "vibe/docs/protocol/study-a/problem-statement.md", "# A\n")
    _write(
        tmp_path,
        "vibe/docs/protocol/study-a/hypotheses.md",
        "# A H\n\n## Hypotheses & Kill Criteria\nH1\n",
    )
    _write(tmp_path, "vibe/docs/protocol/study-b/problem-statement.md", "# B\n")
    _write(tmp_path, "vibe/docs/protocol/study-b/methodology.md", "# B Method\n")
    multi_result = run_markdown_dag(tmp_path, _cfg(profile="lab"))
    assert multi_result.status == "fail"
    multi_rules = {(f.path, f.rule) for f in multi_result.findings}
    assert ("vibe/docs/protocol/study-b", "protocol-missing-section") in multi_rules
    assert ("vibe/docs/protocol/study-a", "protocol-missing-section") not in multi_rules
    assert ("vibe/docs/protocol", "protocol-missing-section") not in multi_rules

    # Directed cycles inside PROTOCOL and LIT_SURVEY are rejected.
    _write(tmp_path, "vibe/docs/protocol/a.md", "# A\n\n[b](b.md)\n")
    _write(tmp_path, "vibe/docs/protocol/b.md", "# B\n\n[a](a.md)\n")
    _write(tmp_path, "vibe/docs/lit/surveys/s1.md", "# S1\n\n[s2](s2.md)\n")
    _write(tmp_path, "vibe/docs/lit/surveys/s2.md", "# S2\n\n[s1](s1.md)\n")
    cycle_result = run_markdown_dag(tmp_path, _cfg(profile="lab"))
    assert cycle_result.status == "fail"
    cycle_paths = {f.path for f in cycle_result.findings if f.rule == "dag-cycle"}
    assert cycle_paths & {"vibe/docs/protocol/a.md", "vibe/docs/protocol/b.md"}
    assert cycle_paths & {"vibe/docs/lit/surveys/s1.md", "vibe/docs/lit/surveys/s2.md"}
