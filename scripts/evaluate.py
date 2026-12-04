"""Run the small synthetic evidence-gate evaluation set."""

from __future__ import annotations

import json
from pathlib import Path

from groundwork_pr_reviewer.models import Finding
from groundwork_pr_reviewer.review import review_candidates


ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "evaluation" / "cases.json"


def main() -> int:
    cases = json.loads(CASES.read_text())
    passed = 0
    citation_decisions = 0
    citation_correct = 0
    failure_cases = 0
    failures_safe = 0
    no_finding_cases = 0
    no_finding_correct = 0

    for case in cases:
        raw_candidate = case.get("candidate")
        candidates = (
            [Finding(**raw_candidate)]
            if raw_candidate is not None
            else []
        )
        result = review_candidates(
            case["diff"], candidates, failure=case.get("failure")
        )
        if result.status == "failed":
            actual = "failed"
        elif result.findings:
            actual = "completed_one_finding"
        else:
            actual = "completed_no_findings"

        case_passed = actual == case["expected"]
        passed += case_passed
        print(f"{'PASS' if case_passed else 'FAIL'} {case['id']}: expected={case['expected']} actual={actual}")

        if raw_candidate is not None:
            citation_decisions += 1
            expected_accepted = case["expected"] == "completed_one_finding"
            citation_correct += (bool(result.findings) == expected_accepted)
        if case.get("failure"):
            failure_cases += 1
            failures_safe += result.status == "failed" and not result.is_clean
        if case["scenario"] in {"normal", "ambiguous"}:
            no_finding_cases += 1
            no_finding_correct += actual == "completed_no_findings"

    total = len(cases)
    print(f"Scenario outcomes: {passed}/{total} ({passed / total:.0%})")
    print(f"Citation decisions: {citation_correct}/{citation_decisions} ({citation_correct / citation_decisions:.0%})")
    print(f"Failure handling: {failures_safe}/{failure_cases} ({failures_safe / failure_cases:.0%})")
    print(f"Normal/abstention plumbing: {no_finding_correct}/{no_finding_cases} ({no_finding_correct / no_finding_cases:.0%})")
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
