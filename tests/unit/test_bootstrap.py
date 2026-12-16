"""Slice 0 bootstrap smoke tests."""

import vibe
from vibe.cli import main


def test_package_metadata() -> None:
    assert vibe.__version__ == "0.1.0"
    assert vibe.CLI_NAME == "vibe"
    assert vibe.CONFIG_FILENAME == "vibe.toml"
    assert vibe.STATE_DIR == ".vibe"


def test_cli_bootstrap_returns_zero() -> None:
    assert main([]) == 0
