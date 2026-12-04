"""Evidence-gated review orchestration."""

from collections.abc import Iterable

from .evidence import validate_findings
from .models import Finding, ReviewResult


def review_candidates(
    diff_text: str,
    candidates: Iterable[Finding],
    *,
    summary: str = "",
    failure: str | None = None,
) -> ReviewResult:
    """Validate candidate output; represent dependency failures explicitly."""
    if failure:
        return ReviewResult(status="failed", failure=failure)

    decision = validate_findings(diff_text, candidates)
    return ReviewResult(
        status="completed",
        findings=decision.accepted,
        summary=summary,
        rejected=decision.rejected,
    )
