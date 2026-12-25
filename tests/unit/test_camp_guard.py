"""Unit tests for goatmap.gates.camp_guard whitelist and safe TTL pruning."""

import os
import time
from pathlib import Path

import pytest

from goatmap.core import (
    BudgetsConfig,
    CampConfig,
    CommandsConfig,
    DagConfig,
    GoatMapConfig,
    ProtectedConfig,
)
from goatmap.gates.camp_guard import run_camp_guard


def _cfg(*, ttl_days: int = 7) -> GoatMapConfig:
    return GoatMapConfig(
        version=2,
        budgets=BudgetsConfig(),
        dag=DagConfig(),
        protected=ProtectedConfig(),
        camp=CampConfig(ttl_days=ttl_days),
        commands=CommandsConfig(),
    )


def _set_age_days(path: Path, days: float) -> None:
    ts = time.time() - (days * 86_400.0)
    os.utime(path, (ts, ts))


def test_tmp_guard_passes_absent_and_whitelisted_entries(tmp_path: Path) -> None:
    assert run_camp_guard(tmp_path, _cfg()).status == "pass"

    logs = tmp_path / "goat" / "camp" / "logs"
    cache = tmp_path / "goat" / "camp" / "cache"
    logs.mkdir(parents=True)
    cache.mkdir(parents=True)
    (logs / "run.log").write_text("ok\n", encoding="utf-8")
    (cache / "verdict.json").write_text("{}\n", encoding="utf-8")

    result = run_camp_guard(tmp_path, _cfg())
    assert result.id == "camp-guard"
    assert result.status == "pass"
    assert result.findings == ()


def test_tmp_guard_flags_foreign_entries_and_never_deletes_them(tmp_path: Path) -> None:
    tmp_dir = tmp_path / "goat" / "camp"
    logs = tmp_dir / "logs"
    cache = tmp_dir / "cache"
    logs.mkdir(parents=True)
    cache.mkdir(parents=True)

    old_log = logs / "old.log"
    old_log.write_text("old\n", encoding="utf-8")
    _set_age_days(old_log, 30)

    fresh_log = logs / "fresh.log"
    fresh_log.write_text("fresh\n", encoding="utf-8")

    old_cache = cache / "old.json"
    old_cache.write_text("{}\n", encoding="utf-8")
    _set_age_days(old_cache, 30)

    foreign_root = tmp_dir / "notes.md"
    foreign_root.write_text("important\n", encoding="utf-8")
    _set_age_days(foreign_root, 90)

    foreign_in_logs = logs / "draft.txt"
    foreign_in_logs.write_text("keep me\n", encoding="utf-8")
    _set_age_days(foreign_in_logs, 90)

    foreign_dir = tmp_dir / "personal"
    foreign_dir.mkdir()
    (foreign_dir / "secret.md").write_text("keep dir\n", encoding="utf-8")

    foreign_nested_dir = cache / "sub"
    foreign_nested_dir.mkdir()

    # prune=False must leave even expired whitelisted files untouched
    readonly_res = run_camp_guard(tmp_path, _cfg(ttl_days=7), prune=False)
    assert readonly_res.status == "fail"
    assert old_log.exists()
    assert old_cache.exists()

    # prune=True removes ONLY expired whitelisted files, never foreign entries
    prune_res = run_camp_guard(tmp_path, _cfg(ttl_days=7), prune=True)
    assert prune_res.status == "fail"
    assert not old_log.exists()
    assert not old_cache.exists()
    assert fresh_log.exists()
    assert foreign_root.exists()
    assert foreign_in_logs.exists()
    assert foreign_dir.exists()
    assert (foreign_dir / "secret.md").exists()
    assert foreign_nested_dir.exists()

    flagged = {finding.path for finding in prune_res.findings}
    assert flagged == {
        "goat/camp/notes.md",
        "goat/camp/logs/draft.txt",
        "goat/camp/personal",
        "goat/camp/cache/sub",
    }
    assert all(f.rule == "camp-foreign-file" for f in prune_res.findings)


def test_tmp_guard_errors_on_non_dir_or_symlink(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    goat_dir = tmp_path / "goat"
    goat_dir.mkdir()
    (goat_dir / "camp").write_text("not a dir\n", encoding="utf-8")
    res_file = run_camp_guard(tmp_path, _cfg())
    assert res_file.status == "error"
    assert res_file.findings[0].rule == "camp-guard-error"

    sym_root = tmp_path / "sym"
    (sym_root / "goat" / "camp" / "logs").mkdir(parents=True)
    (sym_root / "goat" / "camp" / "logs" / "a.log").write_text("ok\n", encoding="utf-8")
    real_is_symlink = Path.is_symlink

    def fake_is_symlink(self: Path) -> bool:
        if self.name == "a.log":
            return True
        return real_is_symlink(self)

    monkeypatch.setattr(Path, "is_symlink", fake_is_symlink)
    res_sym = run_camp_guard(sym_root, _cfg())
    assert res_sym.status == "error"
    assert res_sym.findings[0].rule == "camp-guard-error"
