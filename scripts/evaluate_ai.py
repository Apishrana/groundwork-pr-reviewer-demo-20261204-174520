"""Run the labeled synthetic cases through OpenAI and score line-level matches."""

from __future__ import annotations

import json
import time
from pathlib import Path

from groundwork_pr_reviewer.openai import OpenAIReviewModel

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "evaluation" / "ai_cases.json"


def main() -> int:
    model = OpenAIReviewModel.from_environment()
    cases = json.loads(CASES.read_text())
    true_positives = false_positives = false_negatives = 0
    negative_cases = cases_with_noise = 0
    latencies: list[float] = []
    results = []

    for case in cases:
        started = time.monotonic()
        summary, findings = model.review(
            title=case["title"],
            description=case["description"],
            diff=case["diff"],
            repository_context=case["context"],
            checks="Synthetic evaluation; no external checks.",
        )
        elapsed = time.monotonic() - started
        latencies.append(elapsed)

        expected = {(item["file_path"], item["line"]): item for item in case["expected_findings"]}
        predicted = {(item.file_path, item.line): item for item in findings}
        matched = expected.keys() & predicted.keys()
        tp = len(matched)
        fp = len(predicted.keys() - expected.keys())
        fn = len(expected.keys() - predicted.keys())
        true_positives += tp
        false_positives += fp
        false_negatives += fn
        if not expected:
            negative_cases += 1
            cases_with_noise += bool(findings)
        results.append({
            "id": case["id"],
            "summary": summary,
            "findings": [
                {"file_path": item.file_path, "line": item.line, "title": item.title, "explanation": item.explanation}
                for item in findings
            ],
            "true_positives": tp,
            "false_positives": fp,
            "false_negatives": fn,
            "latency_seconds": round(elapsed, 2),
        })
        print(f"{case['id']}: {len(findings)} finding(s), {elapsed:.2f}s")

    predicted_count = true_positives + false_positives
    expected_count = true_positives + false_negatives
    precision = true_positives / predicted_count if predicted_count else 0.0
    coverage = true_positives / expected_count if expected_count else 1.0
    noise_rate = cases_with_noise / negative_cases if negative_cases else 0.0
    mean_latency = sum(latencies) / len(latencies) if latencies else 0.0
    print(f"Line-match precision: {precision:.1%} ({true_positives}/{predicted_count} predicted findings)")
    print(f"Known-defect coverage: {coverage:.1%} ({true_positives}/{expected_count} labeled defects)")
    print(f"False-positive case rate: {noise_rate:.1%} ({cases_with_noise}/{negative_cases} negative cases)")
    print(f"Mean model latency: {mean_latency:.2f}s ({len(cases)} synthetic cases)")
    output = ROOT / "evaluation" / "latest_ai_results.json"
    output.write_text(json.dumps({
        "model": model.model,
        "case_count": len(cases),
        "line_match_precision": precision,
        "known_defect_coverage": coverage,
        "false_positive_case_rate": noise_rate,
        "mean_latency_seconds": mean_latency,
        "results": results,
        "note": "Line-match metrics are a proxy; manually verify semantic correctness before treating precision as validated.",
    }, indent=2) + "\n")
    print(f"Saved detailed results to {output.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
