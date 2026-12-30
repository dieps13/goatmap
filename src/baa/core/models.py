"""Domain models, constants, exit codes, and typed exceptions for Show Me The Goat."""

import time
from dataclasses import dataclass
from enum import IntEnum
from typing import Literal

__version__ = "0.9.0"
CLI_NAME = "baa"
GOAT_DIR = "goat"
CONFIG_REL_PATH = f"{GOAT_DIR}/config.toml"
CAMP_DIR_REL_PATH = f"{GOAT_DIR}/camp"
TRACKS_DIR_REL_PATH = f"{GOAT_DIR}/tracks"
GEAR_DIR_REL_PATH = f"{GOAT_DIR}/gear"
LITERATURE_ARCHIVE_REL_PATHS: tuple[str, ...] = (
    "literature/archive",
    f"{GOAT_DIR}/literature/archive",
)
FENCE_START = "<!-- goat:start -->"
FENCE_END = "<!-- goat:end -->"


class ExitCode(IntEnum):
    """Strict CLI exit codes defined by the Show Me The Goat CLI contract."""

    PASS = 0
    FAIL = 1
    ERROR = 2


CheckStatus = Literal["pass", "fail", "error", "skip"]

STATUS_TAGS: dict[CheckStatus, str] = {
    "pass": "[PASS]",
    "fail": "[FAIL]",
    "error": "[ERR]",
    "skip": "[SKIP]",
}


@dataclass(frozen=True, slots=True)
class Finding:
    """Single actionable check finding without raw secrets or source-line echoes."""

    path: str | None
    line: int | None
    rule: str
    message: str
    fix: str | None = None

    def to_dict(self) -> dict[str, object]:
        """Serialize finding into a JSON-compatible dictionary."""
        return {
            "path": self.path,
            "line": self.line,
            "rule": self.rule,
            "message": self.message,
            "fix": self.fix,
        }


@dataclass(frozen=True, slots=True)
class GateResult:
    """Outcome for a single check or status probe."""

    id: str
    status: CheckStatus
    duration_ms: int
    findings: tuple[Finding, ...] = ()

    def to_dict(self) -> dict[str, object]:
        """Serialize check result into a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "status": self.status,
            "duration_ms": self.duration_ms,
            "findings": [finding.to_dict() for finding in self.findings],
        }


class BaaError(Exception):
    """Base error with an actionable fix hint and deterministic CLI exit code."""

    def __init__(
        self,
        message: str,
        *,
        fix: str | None = None,
        exit_code: ExitCode = ExitCode.ERROR,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.fix = fix
        self.exit_code = exit_code


class ConfigError(BaaError):
    """Raised when configuration files are malformed or invalid."""


class ConfigNotFoundError(ConfigError):
    """Raised when goat/config.toml is missing."""

    def __init__(
        self,
        message: str,
        *,
        fix: str | None = f"{CLI_NAME} init",
        exit_code: ExitCode = ExitCode.FAIL,
    ) -> None:
        super().__init__(message, fix=fix, exit_code=exit_code)


class SafetyError(BaaError):
    """Raised when filesystem, encoding, symlink, or fence safety checks fail."""


class GitError(BaaError):
    """Raised when invoking git fails or the target is not a valid git repository."""


def elapsed_ms(started_at: float) -> int:
    """Return non-negative elapsed milliseconds since a time.perf_counter() timestamp."""
    return max(0, int((time.perf_counter() - started_at) * 1000))
