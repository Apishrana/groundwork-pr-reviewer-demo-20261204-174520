"""Small data models shared by review and evidence validation."""

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True, slots=True)
class Finding:
    """A candidate issue tied to one line in the pull request diff."""

    file_path: str
    line: int
    title: str
    explanation: str


@dataclass(frozen=True, slots=True)
class ReviewResult:
    """A completed review or an explicit failure; failures are never clean reviews."""

    status: Literal["completed", "failed"]
    findings: tuple[Finding, ...] = ()
    failure: str | None = None
    summary: str = ""
    rejected: tuple[tuple[Finding, str], ...] = ()

    @property
    def is_clean(self) -> bool:
        """True only when review completed successfully and found no supported issue."""
        return self.status == "completed" and not self.findings
