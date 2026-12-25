"""Unit tests for goatmap.gates.gear_checks (goat/gear/*.py)."""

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
from goatmap.gates.gear_checks import run_gear_checks


def _default_config() -> GoatMapConfig:
    return GoatMapConfig(
        version=2,
        budgets=BudgetsConfig(),
        dag=DagConfig(),
        protected=ProtectedConfig(),
        camp=CampConfig(),
        commands=CommandsConfig(),
    )


def _write_check(repo_root: Path, filename: str, body: str) -> Path:
    checks_dir = repo_root / "goat" / "gear"
    checks_dir.mkdir(parents=True, exist_ok=True)
    script = checks_dir / filename
    script.write_text(body, encoding="utf-8")
    return script


def test_custom_checks_passes_when_dir_absent_or_empty(tmp_path: Path) -> None:
    absent = run_gear_checks(tmp_path, _default_config())
    assert absent.id == "gear-checks"
    assert absent.status == "pass"

    (tmp_path / "goat" / "gear").mkdir(parents=True)
    empty = run_gear_checks(tmp_path, _default_config())
    assert empty.status == "pass"


def test_custom_checks_runs_in_order_and_skips_non_files(tmp_path: Path) -> None:
    log_path = tmp_path / "order.log"
    _write_check(
        tmp_path,
        "02_second.py",
        (
            "from pathlib import Path\n"
            f"with Path({str(log_path)!r}).open('a', encoding='utf-8') as f:\n"
            "    f.write('02_second\\n')\n"
        ),
    )
    _write_check(
        tmp_path,
        "01_first.py",
        (
            "from pathlib import Path\n"
            f"with Path({str(log_path)!r}).open('a', encoding='utf-8') as f:\n"
            "    f.write('01_first\\n')\n"
        ),
    )
    (tmp_path / "goat" / "gear" / "ignore.txt").write_text("skip\n", encoding="utf-8")
    (tmp_path / "goat" / "gear" / "subdir.py").mkdir()

    result = run_gear_checks(tmp_path, _default_config())
    assert result.status == "pass"
    assert log_path.read_text(encoding="utf-8").splitlines() == ["01_first", "02_second"]


def test_custom_checks_reports_fail_error_timeout_and_symlink(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write_check(tmp_path, "01_fail.py", "import sys\nprint('bad check')\nsys.exit(1)\n")
    res_fail = run_gear_checks(tmp_path, _default_config())
    assert res_fail.status == "fail"
    assert res_fail.findings[0].path == "goat/gear/01_fail.py"
    assert res_fail.findings[0].rule == "gear-check-failed"
    assert res_fail.findings[0].message == "bad check"

    _write_check(tmp_path, "02_crash.py", "import sys\nsys.exit(3)\n")
    res_err = run_gear_checks(tmp_path, _default_config())
    assert res_err.status == "error"
    assert [f.rule for f in res_err.findings] == ["gear-check-failed", "gear-check-error"]

    slow_root = tmp_path / "slow"
    _write_check(slow_root, "01_slow.py", "import time\ntime.sleep(5)\n")
    res_timeout = run_gear_checks(slow_root, _default_config(), timeout=0.2)
    assert res_timeout.status == "error"
    assert "timed out" in res_timeout.findings[0].message

    link_root = tmp_path / "sym"
    _write_check(link_root, "01_linked.py", "import sys\nsys.exit(0)\n")
    real_is_symlink = Path.is_symlink

    def fake_is_symlink(self: Path) -> bool:
        if self.name == "01_linked.py":
            return True
        return real_is_symlink(self)

    monkeypatch.setattr(Path, "is_symlink", fake_is_symlink)
    res_sym = run_gear_checks(link_root, _default_config())
    assert res_sym.status == "error"
    assert res_sym.findings[0].rule == "gear-checks-error"


def test_custom_checks_refuses_file_instead_of_dir(tmp_path: Path) -> None:
    goat_dir = tmp_path / "goat"
    goat_dir.mkdir(parents=True)
    (goat_dir / "gear").write_text("not a dir\n", encoding="utf-8")

    result = run_gear_checks(tmp_path, _default_config())
    assert result.status == "error"
    assert result.findings[0].rule == "gear-checks-error"


def test_custom_checks_surfaces_exit2_stderr_sanitizes_ansi_and_closes_stdin(
    tmp_path: Path,
) -> None:
    _write_check(
        tmp_path,
        "01_stdin.py",
        "import sys\nassert sys.stdin.read() == ''\n",
    )
    _write_check(
        tmp_path,
        "02_ansi.py",
        "import sys\nsys.stderr.write('\\x1b[31mbad\\x1b[0m\\n')\nsys.exit(1)\n",
    )
    _write_check(
        tmp_path,
        "03_err2.py",
        "import sys\nsys.stderr.write('git ls-files failed\\n')\nsys.exit(2)\n",
    )

    result = run_gear_checks(tmp_path, _default_config())
    assert result.status == "error"
    by_path = {finding.path: finding for finding in result.findings}
    assert "goat/gear/01_stdin.py" not in by_path
    ansi_msg = by_path["goat/gear/02_ansi.py"].message
    assert "\x1b" not in ansi_msg
    assert "bad" in ansi_msg
    assert by_path["goat/gear/03_err2.py"].rule == "gear-check-error"
    assert by_path["goat/gear/03_err2.py"].message == "git ls-files failed"
