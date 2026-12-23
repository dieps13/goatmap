"""Unit tests for vibe.gates.ratchets."""

import os
import subprocess
from datetime import date
from pathlib import Path

import pytest

from vibe.core import (
    CommandsConfig,
    ConfigError,
    GatesConfig,
    PathsConfig,
    RepoConfig,
    SafetyError,
    VibeConfig,
)
from vibe.core.config import ExceptionEntry, RatchetRule
from vibe.gates.ratchets import (
    active_floor_waiver_ids,
    evaluate_ratchets_and_exceptions,
    is_protected_edit_allowed_by_ratchets,
)


def _git(repo_root: Path, *args: str) -> None:
    subprocess.run(
        ["git", *args],
        cwd=repo_root,
        shell=False,
        check=True,
        capture_output=True,
    )


def _init_repo(repo_root: Path, files: dict[str, str] | None = None) -> None:
    _git(repo_root, "init")
    _git(repo_root, "config", "user.email", "test@example.com")
    _git(repo_root, "config", "user.name", "Test User")
    if files:
        for rel, content in files.items():
            target = repo_root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        _git(repo_root, "add", ".")
        _git(repo_root, "commit", "-m", "initial")


def _config(
    *,
    ratchets: tuple[RatchetRule, ...] = (),
    exceptions: tuple[ExceptionEntry, ...] = (),
    source_path: str = "vibe.toml",
) -> VibeConfig:
    return VibeConfig(
        version=1,
        repo=RepoConfig(),
        paths=PathsConfig(),
        gates=GatesConfig(ratchets=ratchets, exceptions=exceptions),
        commands=CommandsConfig(),
        source_path=source_path,
    )


def test_ratchets_tighten_and_equal_pass_silently(tmp_path: Path) -> None:
    _init_repo(
        tmp_path,
        {
            "cfg.toml": "min_cov = 80\nmax_warn = 10\neq_cov = 70\n",
        },
    )
    (tmp_path / "cfg.toml").write_text(
        "min_cov = 85\nmax_warn = 8\neq_cov = 70\n",
        encoding="utf-8",
    )
    cfg = _config(
        ratchets=(
            RatchetRule("cov", "cfg.toml", r"min_cov\s*=\s*([0-9.]+)", "min", "external"),
            RatchetRule("warn", "cfg.toml", r"max_warn\s*=\s*([0-9.]+)", "max", "project"),
            RatchetRule("eq", "cfg.toml", r"eq_cov\s*=\s*([0-9.]+)", "min", "suite"),
        )
    )

    findings = evaluate_ratchets_and_exceptions(tmp_path, cfg, today=date(2026, 6, 1))
    assert findings == []


def test_ratchets_loosen_fail_tier_order_and_redaction(tmp_path: Path) -> None:
    _init_repo(
        tmp_path,
        {
            "cfg.toml": (
                "suite_min = 50  # SECRET_LINE_A\n"
                "proj_max = 5  # SECRET_LINE_B\n"
                "ext_min = 90  # SECRET_LINE_C\n"
            ),
        },
    )
    (tmp_path / "cfg.toml").write_text(
        "suite_min = 40  # SECRET_LINE_A\n"
        "proj_max = 9  # SECRET_LINE_B\n"
        "ext_min = 80  # SECRET_LINE_C\n",
        encoding="utf-8",
    )
    cfg = _config(
        ratchets=(
            RatchetRule("r-suite", "cfg.toml", r"suite_min\s*=\s*([0-9.]+)", "min", "suite"),
            RatchetRule("r-proj", "cfg.toml", r"proj_max\s*=\s*([0-9.]+)", "max", "project"),
            RatchetRule("r-ext", "cfg.toml", r"ext_min\s*=\s*([0-9.]+)", "min", "external"),
        )
    )

    findings = evaluate_ratchets_and_exceptions(tmp_path, cfg, today=date(2026, 6, 1))
    assert [f.rule for f in findings] == [
        "ratchet-loosened",
        "ratchet-loosened",
        "ratchet-loosened",
    ]
    assert "r-ext" in findings[0].message
    assert "external" in findings[0].message
    assert "r-proj" in findings[1].message
    assert "project" in findings[1].message
    assert "r-suite" in findings[2].message
    assert "suite" in findings[2].message
    for finding in findings:
        assert "SECRET_LINE" not in finding.message
        assert "SECRET_LINE" not in (finding.fix or "")


def test_ratchets_exception_active_vs_expired(tmp_path: Path) -> None:
    _init_repo(tmp_path, {"cfg.toml": "min_cov = 80\n"})
    (tmp_path / "cfg.toml").write_text("min_cov = 75\n", encoding="utf-8")
    ratchet = RatchetRule("cov", "cfg.toml", r"min_cov\s*=\s*([0-9.]+)", "min", "external")

    active_cfg = _config(
        ratchets=(ratchet,),
        exceptions=(ExceptionEntry("cov", "owner", "migration", "2026-06-01"),),
    )
    assert (
        evaluate_ratchets_and_exceptions(tmp_path, active_cfg, today=date(2026, 6, 1)) == []
    )

    expired_cfg = _config(
        ratchets=(ratchet,),
        exceptions=(ExceptionEntry("cov", "owner", "migration", "2026-05-31"),),
    )
    findings = evaluate_ratchets_and_exceptions(tmp_path, expired_cfg, today=date(2026, 6, 1))
    assert [(f.path, f.rule) for f in findings] == [
        ("vibe.toml", "exception-expired"),
        ("cfg.toml", "ratchet-loosened"),
    ]


def test_ratchets_unborn_head_and_missing_files_skip_gracefully(tmp_path: Path) -> None:
    _init_repo(tmp_path)
    (tmp_path / "cfg.toml").write_text("min_cov = 80\n", encoding="utf-8")
    cfg = _config(
        ratchets=(RatchetRule("cov", "cfg.toml", r"min_cov\s*=\s*([0-9.]+)", "min"),),
    )
    assert evaluate_ratchets_and_exceptions(tmp_path, cfg, today=date(2026, 6, 1)) == []

    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-m", "initial")
    (tmp_path / "cfg.toml").unlink()
    assert evaluate_ratchets_and_exceptions(tmp_path, cfg, today=date(2026, 6, 1)) == []


@pytest.mark.parametrize("bad_value", ["abc", "inf", "nan"])
def test_ratchets_non_numeric_or_non_finite_raises_config_error(
    tmp_path: Path, bad_value: str
) -> None:
    _init_repo(tmp_path, {"cfg.toml": f"val = {bad_value}\n"})
    cfg = _config(
        ratchets=(RatchetRule("r1", "cfg.toml", r"val\s*=\s*(\S+)", "min"),),
    )
    with pytest.raises(ConfigError) as exc_info:
        evaluate_ratchets_and_exceptions(tmp_path, cfg, today=date(2026, 6, 1))
    assert bad_value not in exc_info.value.message


def test_ratchets_refuse_hardlink_and_symlink(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _init_repo(tmp_path, {"cfg.toml": "min_cov = 80\n"})
    cfg = _config(
        ratchets=(RatchetRule("cov", "cfg.toml", r"min_cov\s*=\s*([0-9.]+)", "min"),),
    )

    hardlink = tmp_path / "cfg_link.toml"
    os.link(tmp_path / "cfg.toml", hardlink)
    try:
        with pytest.raises(SafetyError):
            evaluate_ratchets_and_exceptions(tmp_path, cfg, today=date(2026, 6, 1))
        with pytest.raises(SafetyError):
            is_protected_edit_allowed_by_ratchets(tmp_path, cfg, "cfg.toml")
    finally:
        hardlink.unlink()

    real_is_symlink = Path.is_symlink

    def fake_symlink(self: Path) -> bool:
        if self.name == "cfg.toml":
            return True
        return real_is_symlink(self)

    monkeypatch.setattr(Path, "is_symlink", fake_symlink)
    with pytest.raises(SafetyError):
        evaluate_ratchets_and_exceptions(tmp_path, cfg, today=date(2026, 6, 1))
    with pytest.raises(SafetyError):
        is_protected_edit_allowed_by_ratchets(tmp_path, cfg, "cfg.toml")


def test_active_floor_waiver_ids_filters_prefix_and_expiry() -> None:
    cfg = _config(
        exceptions=(
            ExceptionEntry("floor:untagged-todo:a.py", "o", "r", "2026-06-01"),
            ExceptionEntry("floor:new-suppression:b.py", "o", "r", "2026-05-31"),
            ExceptionEntry("cov-min", "o", "r", "2026-12-31"),
        )
    )
    assert active_floor_waiver_ids(cfg, today=date(2026, 6, 1)) == {"floor:untagged-todo:a.py"}


def test_protected_edit_allowed_tightening_only_and_rejects_mixed_or_loosen(
    tmp_path: Path,
) -> None:
    _init_repo(
        tmp_path,
        {"ruff.toml": "line_length = 100\nmin_cov = 80 # keep\n"},
    )
    cfg = _config(
        ratchets=(RatchetRule("cov", "ruff.toml", r"min_cov\s*=\s*([0-9.]+)", "min"),),
    )

    # Zero diff fails closed.
    assert is_protected_edit_allowed_by_ratchets(tmp_path, cfg, "ruff.toml") is False

    # Tightening with wider digit count and identical prefix/suffix passes.
    (tmp_path / "ruff.toml").write_text(
        "line_length = 100\nmin_cov = 100 # keep\n",
        encoding="utf-8",
    )
    assert is_protected_edit_allowed_by_ratchets(tmp_path, cfg, "ruff.toml") is True

    # Modified suffix on the ratchet line fails.
    (tmp_path / "ruff.toml").write_text(
        "line_length = 100\nmin_cov = 100 # edited\n",
        encoding="utf-8",
    )
    assert is_protected_edit_allowed_by_ratchets(tmp_path, cfg, "ruff.toml") is False

    # Tightening mixed with unrelated line change fails.
    (tmp_path / "ruff.toml").write_text(
        "line_length = 120\nmin_cov = 90 # keep\n",
        encoding="utf-8",
    )
    assert is_protected_edit_allowed_by_ratchets(tmp_path, cfg, "ruff.toml") is False

    # Extra blank line changes line count and fails.
    (tmp_path / "ruff.toml").write_text(
        "line_length = 100\nmin_cov = 90 # keep\n\n",
        encoding="utf-8",
    )
    assert is_protected_edit_allowed_by_ratchets(tmp_path, cfg, "ruff.toml") is False

    # Loosening fails.
    (tmp_path / "ruff.toml").write_text(
        "line_length = 100\nmin_cov = 75 # keep\n",
        encoding="utf-8",
    )
    assert is_protected_edit_allowed_by_ratchets(tmp_path, cfg, "ruff.toml") is False


def test_protected_edit_rejects_conflicting_ratchet_on_same_line(tmp_path: Path) -> None:
    _init_repo(tmp_path, {"cfg.toml": "limit = 50\n"})
    cfg = _config(
        ratchets=(
            RatchetRule("r-min", "cfg.toml", r"limit\s*=\s*([0-9]+)", "min"),
            RatchetRule("r-max", "cfg.toml", r"limit\s*=\s*([0-9]+)", "max"),
        )
    )
    (tmp_path / "cfg.toml").write_text("limit = 60\n", encoding="utf-8")
    assert is_protected_edit_allowed_by_ratchets(tmp_path, cfg, "cfg.toml") is False


def test_protected_edit_allows_only_exception_deletion_in_vibe_toml(tmp_path: Path) -> None:
    base_toml = (
        "version = 1\n\n"
        "[gates]\n"
        'enabled = ["floor-guard"]\n\n'
        "[[gates.exceptions]]\n"
        'id = "e1"\nowner = "a"\nreason = "r1"\nexpiry = "2026-12-31"\n\n'
        "[[gates.exceptions]]\n"
        'id = "e2"\nowner = "b"\nreason = "r2"\nexpiry = "2026-12-31"\n'
    )
    _init_repo(tmp_path, {"vibe.toml": base_toml})
    cfg = _config()

    # Delete one exception entry only.
    (tmp_path / "vibe.toml").write_text(
        "version = 1\n\n"
        "[gates]\n"
        'enabled = ["floor-guard"]\n\n'
        "[[gates.exceptions]]\n"
        'id = "e2"\nowner = "b"\nreason = "r2"\nexpiry = "2026-12-31"\n',
        encoding="utf-8",
    )
    assert is_protected_edit_allowed_by_ratchets(tmp_path, cfg, "vibe.toml") is True

    # Delete all exceptions (omitting key).
    (tmp_path / "vibe.toml").write_text(
        'version = 1\n\n[gates]\nenabled = ["floor-guard"]\n',
        encoding="utf-8",
    )
    assert is_protected_edit_allowed_by_ratchets(tmp_path, cfg, "vibe.toml") is True

    # Delete exception + change unrelated config key fails.
    (tmp_path / "vibe.toml").write_text(
        'version = true\n\n[gates]\nenabled = ["floor-guard"]\n',
        encoding="utf-8",
    )
    assert is_protected_edit_allowed_by_ratchets(tmp_path, cfg, "vibe.toml") is False

    # Replace/add exception fails.
    (tmp_path / "vibe.toml").write_text(
        "version = 1\n\n"
        "[gates]\n"
        'enabled = ["floor-guard"]\n\n'
        "[[gates.exceptions]]\n"
        'id = "e3"\nowner = "c"\nreason = "r3"\nexpiry = "2026-12-31"\n',
        encoding="utf-8",
    )
    assert is_protected_edit_allowed_by_ratchets(tmp_path, cfg, "vibe.toml") is False

    # Duplicate remaining exception fails.
    (tmp_path / "vibe.toml").write_text(
        "version = 1\n\n"
        "[gates]\n"
        'enabled = ["floor-guard"]\n\n'
        "[[gates.exceptions]]\n"
        'id = "e1"\nowner = "a"\nreason = "r1"\nexpiry = "2026-12-31"\n\n'
        "[[gates.exceptions]]\n"
        'id = "e1"\nowner = "a"\nreason = "r1"\nexpiry = "2026-12-31"\n',
        encoding="utf-8",
    )
    assert is_protected_edit_allowed_by_ratchets(tmp_path, cfg, "vibe.toml") is False

    # Malformed TOML fails closed.
    (tmp_path / "vibe.toml").write_text("version = [broken\n", encoding="utf-8")
    assert is_protected_edit_allowed_by_ratchets(tmp_path, cfg, "vibe.toml") is False


def test_protected_edit_allows_deleting_last_exception_and_gates_section(tmp_path: Path) -> None:
    _init_repo(
        tmp_path,
        {
            ".vibe/vibe.toml": (
                "version = 1\n\n"
                "[[gates.exceptions]]\n"
                'id = "e1"\nowner = "a"\nreason = "r1"\nexpiry = "2026-12-31"\n'
            )
        },
    )
    cfg = _config(source_path=".vibe/vibe.toml")
    (tmp_path / ".vibe" / "vibe.toml").write_text("version = 1\n", encoding="utf-8")
    assert is_protected_edit_allowed_by_ratchets(tmp_path, cfg, ".vibe/vibe.toml") is True


def test_ratchets_multi_match_loosening_and_count_change(tmp_path: Path) -> None:
    _init_repo(tmp_path, {"cfg.toml": "cov = 80\ncov = 80\n"})
    cfg = _config(
        ratchets=(RatchetRule("cov", "cfg.toml", r"cov\s*=\s*([0-9.]+)", "min"),),
    )

    # Loosening match #2 while match #1 stays unchanged must fail.
    (tmp_path / "cfg.toml").write_text("cov = 80\ncov = 70\n", encoding="utf-8")
    findings = evaluate_ratchets_and_exceptions(tmp_path, cfg, today=date(2026, 6, 1))
    assert len(findings) == 1
    assert findings[0].rule == "ratchet-loosened"

    # Inserting an extra match shifts/changes count and must fail closed.
    (tmp_path / "cfg.toml").write_text("cov = 99\ncov = 80\ncov = 80\n", encoding="utf-8")
    count_findings = evaluate_ratchets_and_exceptions(tmp_path, cfg, today=date(2026, 6, 1))
    assert len(count_findings) == 1
    assert count_findings[0].rule == "ratchet-loosened"


def test_ratchets_decimal_precision_and_rejects_underscore_or_unicode_digits(
    tmp_path: Path,
) -> None:
    _init_repo(tmp_path, {"cfg.toml": "big = 9007199254740993\n"})
    cfg = _config(
        ratchets=(RatchetRule("big", "cfg.toml", r"big\s*=\s*(\S+)", "min"),),
    )
    (tmp_path / "cfg.toml").write_text("big = 9007199254740992\n", encoding="utf-8")
    findings = evaluate_ratchets_and_exceptions(tmp_path, cfg, today=date(2026, 6, 1))
    assert len(findings) == 1
    assert findings[0].rule == "ratchet-loosened"

    for bad_num in ("9_0", "\u0669\u0660"):
        (tmp_path / "cfg.toml").write_text(f"big = {bad_num}\n", encoding="utf-8")
        with pytest.raises(ConfigError):
            evaluate_ratchets_and_exceptions(tmp_path, cfg, today=date(2026, 6, 1))


def test_protected_edit_rejects_crlf_and_bom_flip(tmp_path: Path) -> None:
    _init_repo(tmp_path, {"ruff.toml": "line_length = 100\nmin_cov = 80\n"})
    _git(tmp_path, "config", "core.autocrlf", "false")
    cfg = _config(
        ratchets=(RatchetRule("cov", "ruff.toml", r"min_cov\s*=\s*([0-9]+)", "min"),),
    )

    # Tightening while converting LF to CRLF must fail closed when autocrlf=false.
    (tmp_path / "ruff.toml").write_bytes(b"line_length = 100\r\nmin_cov = 85\r\n")
    assert is_protected_edit_allowed_by_ratchets(tmp_path, cfg, "ruff.toml") is False

    # Tightening while adding a UTF-8 BOM must fail closed.
    (tmp_path / "ruff.toml").write_bytes(b"\xef\xbb\xbfline_length = 100\nmin_cov = 85\n")
    assert is_protected_edit_allowed_by_ratchets(tmp_path, cfg, "ruff.toml") is False

    # Tightening with LF->CRLF flip under autocrlf=true must still fail when eol=lf is pinned.
    _git(tmp_path, "config", "core.autocrlf", "true")
    (tmp_path / ".gitattributes").write_text("ruff.toml text eol=lf\n", encoding="utf-8")
    (tmp_path / "ruff.toml").write_bytes(b"line_length = 100\r\nmin_cov = 85\r\n")
    assert is_protected_edit_allowed_by_ratchets(tmp_path, cfg, "ruff.toml") is False


def test_ratchets_git_ls_tree_error_raises_git_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from vibe.core import GitError
    from vibe.gates import ratchets as ratchets_mod

    _init_repo(tmp_path, {"cfg.toml": "min_cov = 80\n"})
    cfg = _config(
        ratchets=(RatchetRule("cov", "cfg.toml", r"min_cov\s*=\s*([0-9]+)", "min"),),
    )
    real_run_git = ratchets_mod.run_git

    def fake_run_git(
        repo_root: Path,
        args: list[str] | tuple[str, ...],
        *,
        timeout: float = 10.0,
        preserve_newlines: bool = False,
    ) -> subprocess.CompletedProcess[str]:
        if list(args)[:1] == ["ls-tree"]:
            return subprocess.CompletedProcess(["git", *args], 128, "", "corrupt index")
        return real_run_git(repo_root, args, timeout=timeout, preserve_newlines=preserve_newlines)

    monkeypatch.setattr(ratchets_mod, "run_git", fake_run_git)
    with pytest.raises(GitError):
        evaluate_ratchets_and_exceptions(tmp_path, cfg, today=date(2026, 6, 1))
