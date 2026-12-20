"""Domain models, constants, exit codes, and typed exceptions for Vibe."""

from dataclasses import dataclass
from enum import IntEnum
from typing import Literal

__version__ = "0.1.0"
CLI_NAME = "vibe"
CONFIG_FILENAME = "vibe.toml"
STATE_DIR = ".vibe"
MANIFEST_FILENAME = "manifest.json"
FENCE_START = "<!-- vibe:start -->"
FENCE_END = "<!-- vibe:end -->"


class ExitCode(IntEnum):
    """Strict CLI exit codes defined by the Vibe CLI contract."""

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
    """Outcome for a single gate or doctor check."""

    id: str
    status: CheckStatus
    duration_ms: int
    findings: tuple[Finding, ...] = ()

    def to_dict(self) -> dict[str, object]:
        """Serialize gate result into a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "status": self.status,
            "duration_ms": self.duration_ms,
            "findings": [finding.to_dict() for finding in self.findings],
        }


class VibeError(Exception):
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


class ConfigError(VibeError):
    """Raised when configuration or manifest files are malformed or invalid."""


class ConfigNotFoundError(ConfigError):
    """Raised when the repository configuration file is missing."""

    def __init__(
        self,
        message: str,
        *,
        fix: str | None = f"{CLI_NAME} init",
        exit_code: ExitCode = ExitCode.FAIL,
    ) -> None:
        super().__init__(message, fix=fix, exit_code=exit_code)


class SafetyError(VibeError):
    """Raised when filesystem, encoding, symlink, or fence safety checks fail."""


class GitError(VibeError):
    """Raised when invoking git fails or the target is not a valid git repository."""
