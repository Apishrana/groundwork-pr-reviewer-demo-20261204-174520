"""Fail-closed checks that candidate findings cite changed lines."""

from dataclasses import dataclass
from collections.abc import Iterable

from .diff import added_lines
from .models import Finding


@dataclass(frozen=True, slots=True)
class EvidenceDecision:
    accepted: tuple[Finding, ...]
    rejected: tuple[tuple[Finding, str], ...]


def validate_findings(diff_text: str, findings: Iterable[Finding]) -> EvidenceDecision:
    """Accept only complete findings whose file and line occur in the diff."""
    changed = added_lines(diff_text)
    accepted: list[Finding] = []
    rejected: list[tuple[Finding, str]] = []

    for finding in findings:
        if (
            not finding.file_path.strip()
            or not finding.title.strip()
            or not finding.explanation.strip()
        ):
            rejected.append(
                (finding, "Finding must include a file, title, and explanation.")
            )
        elif finding.line < 1:
            rejected.append((finding, "Line number must be positive."))
        elif finding.file_path not in changed:
            rejected.append(
                (finding, "File is not present with added lines in this diff.")
            )
        elif finding.line not in changed[finding.file_path]:
            rejected.append((finding, "Line is not an added line in this diff."))
        else:
            accepted.append(finding)

    return EvidenceDecision(tuple(accepted), tuple(rejected))
