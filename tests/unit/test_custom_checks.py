"""Unit tests for vibe.gates.custom_checks."""

from pathlib import Path

import pytest

from vibe.core import (
    CommandsConfig,
    GatesConfig,
    PathsConfig,
    RepoConfig,
    VibeConfig,
)
from vibe.gates.custom_checks import run_custom_checks


def _default_config() -> VibeConfig:
    return VibeConfig(
        version=1,
        repo=RepoConfig(),
        paths=PathsConfig(),
        gates=GatesConfig(),
        commands=CommandsConfig(),
    )


def _write_check(repo_root: Path, filename: str, body: str) -> Path:
    checks_dir = repo_root / ".vibe" / "checks"
    checks_dir.mkdir(parents=True, exist_ok=True)
    script = checks_dir / filename
    script.write_text(body, encoding="utf-8")
    return script


def test_custom_checks_passes_when_dir_absent(tmp_path: Path) -> None:
    result = run_custom_checks(tmp_path, _default_config())

    assert result.id == "custom-checks"
    assert result.status == "pass"
    assert result.findings == ()


def test_custom_checks_passes_when_dir_empty(tmp_path: Path) -> None:
    (tmp_path / ".vibe" / "checks").mkdir(parents=True)

    result = run_custom_checks(tmp_path, _default_config())

    assert result.id == "custom-checks"
    assert result.status == "pass"
    assert result.findings == ()


def test_custom_checks_runs_in_lexicographical_order_and_skips_non_files(
    tmp_path: Path,
) -> None:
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
    (tmp_path / ".vibe" / "checks" / "ignore.txt").write_text("not python\n", encoding="utf-8")
    (tmp_path / ".vibe" / "checks" / "subdir.py").mkdir()

    result = run_custom_checks(tmp_path, _default_config())

    assert result.status == "pass"
    assert result.findings == ()
    assert log_path.read_text(encoding="utf-8").splitlines() == ["01_first", "02_second"]


@pytest.mark.parametrize(
    ("body", "expected_message"),
    [
        (
            "import sys\nsys.stderr.write('\\n  ' + 'x' * 250 + '\\n')\nsys.exit(1)\n",
            "x" * 200,
        ),
        (
            "import sys\nsys.stdout.write('stdout reason\\n')\nsys.exit(1)\n",
            "stdout reason",
        ),
        ("import sys\nsys.exit(1)\n", "Custom check failed (exit 1)"),
    ],
)
def test_custom_checks_reports_exit_1_as_fail(
    tmp_path: Path, body: str, expected_message: str
) -> None:
    _write_check(tmp_path, "02_fail.py", body)

    result = run_custom_checks(tmp_path, _default_config())

    assert result.status == "fail"
    assert len(result.findings) == 1
    finding = result.findings[0]
    assert finding.path == ".vibe/checks/02_fail.py"
    assert finding.line is None
    assert finding.rule == "custom-check-failed"
    assert finding.message == expected_message
    assert len(finding.message) <= 200


def test_custom_checks_reports_non_1_exit_as_error(tmp_path: Path) -> None:
    _write_check(tmp_path, "03_crash.py", "import sys\nsys.exit(3)\n")

    result = run_custom_checks(tmp_path, _default_config())

    assert result.status == "error"
    assert len(result.findings) == 1
    finding = result.findings[0]
    assert finding.path == ".vibe/checks/03_crash.py"
    assert finding.line is None
    assert finding.rule == "custom-check-error"
    assert "3" in finding.message


def test_custom_checks_error_precedes_fail(tmp_path: Path) -> None:
    _write_check(tmp_path, "01_fail.py", "import sys\nsys.exit(1)\n")
    _write_check(tmp_path, "02_err.py", "import sys\nsys.exit(3)\n")

    result = run_custom_checks(tmp_path, _default_config())

    assert result.status == "error"
    assert [f.rule for f in result.findings] == ["custom-check-failed", "custom-check-error"]


def test_custom_checks_reports_timeout_as_error(tmp_path: Path) -> None:
    _write_check(tmp_path, "01_slow.py", "import time\ntime.sleep(5)\n")

    result = run_custom_checks(tmp_path, _default_config(), timeout=0.2)

    assert result.status == "error"
    assert len(result.findings) == 1
    finding = result.findings[0]
    assert finding.path == ".vibe/checks/01_slow.py"
    assert finding.line is None
    assert finding.rule == "custom-check-error"
    assert "timed out" in finding.message


def test_custom_checks_refuses_symlinked_script(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write_check(tmp_path, "01_linked.py", "import sys\nsys.exit(0)\n")

    original_is_symlink = Path.is_symlink

    def fake_is_symlink(self: Path) -> bool:
        if self.name == "01_linked.py":
            return True
        return original_is_symlink(self)

    monkeypatch.setattr(Path, "is_symlink", fake_is_symlink)

    result = run_custom_checks(tmp_path, _default_config())

    assert result.status == "error"
    assert len(result.findings) == 1
    finding = result.findings[0]
    assert finding.path is None
    assert finding.line is None
    assert finding.rule == "custom-checks-error"


def test_custom_checks_refuses_checks_file_instead_of_dir(tmp_path: Path) -> None:
    vibe_dir = tmp_path / ".vibe"
    vibe_dir.mkdir()
    (vibe_dir / "checks").write_text("not a directory\n", encoding="utf-8")

    result = run_custom_checks(tmp_path, _default_config())

    assert result.status == "error"
    assert len(result.findings) == 1
    finding = result.findings[0]
    assert finding.path is None
    assert finding.line is None
    assert finding.rule == "custom-checks-error"
