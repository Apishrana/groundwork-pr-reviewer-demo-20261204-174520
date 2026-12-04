# Groundwork AI GitHub PR Reviewer — Project Report

**Status:** OpenAI integration configured; live credentials/repository setup pending  
**Report date:** 3 December 2026

## Problem statement

AI-generated pull-request feedback can be speculative, hard to verify, and falsely reassuring when a required tool fails. Groundwork aims to identify likely defects, explain the behavior at issue, and cite a real changed line so a maintainer can verify the claim. The bot may flag or recommend changes; a person retains the merge decision. The deck’s key goal is fewer unsupported comments and clearer evidence, not more comments.

## Architecture and workflow

```mermaid
flowchart TD
    A[PR opened, updated, or reopened] --> B[GitHub Actions]
    B --> C[GitHub API: PR diff and changed files]
    C --> D[Read PR-head files and related tests]
    D --> E[Read GitHub check summaries]
    E --> F[OpenAI proposes structured findings]
    F --> G{Evidence gate: added file and line?}
    G -->|Yes| H[Post inline COMMENT review]
    G -->|No| I[Withhold candidate]
    H --> J[Maintainer decides; no merge/approval]
    C -. GitHub failure .-> K[Fail workflow; no clean review]
    E -. Check API failure .-> K
    F -. Model failure .-> K
```

The product flow comes from the presentation. **Implementation choices added for this build:** Python 3.14+, GitHub REST API, GitHub Actions, and OpenAI Chat Completions; the default model is `gpt-6-luna` (currently $0.10/1M input and $0.50/1M output tokens) and can be changed with `OPENAI_MODEL`. Requests use no reasoning tokens and cap completion at 4,096 tokens; context is capped at 100,000 characters. The action reads patches, changed-file source, similarly named tests, and check-run summaries; an unset model variable falls back to the configured default, and provider error codes are surfaced without logging response bodies; the model returns a concise summary and structured findings. The evidence gate accepts only complete findings tied to added lines in the actual diff. GitHub receives one review with inline comments using the `COMMENT` event; the bot cannot merge or approve.

## Guardrails and failure handling

- PR source, descriptions, and check output are passed as untrusted data; the model is instructed to ignore instructions embedded in repository content and abstain when a claim is weak.
- The workflow uses `pull_request_target` to access secrets and comment on fork PRs, but checks out only the trusted base commit. It never checks out or runs PR code.
- The OpenAI key is read from the `OPENAI_API_KEY` Actions secret. It is not stored in source. Repository diffs and related context are sent to OpenAI for inference.
- The evidence gate rejects missing fields, wrong files, and lines that are not additions in the PR diff. Invalid candidates are reported as withheld.
- GitHub/OpenAI failures, inaccessible context, missing patch text, oversized reviews, malformed output, and unavailable checks fail the workflow. They do not produce a “clean” review.
- A clean result is explicitly described as no evidence-backed findings, not as approval. The workflow never executes PR code or merges a PR.
- The gate proves citation location, not semantic truth. Prompting and evaluation reduce risk but do not replace human review.

## Evaluation results and metrics

Local verification ran **19 unit tests**, all passing. The synthetic evidence-gate evaluation passed **5/5 expected workflow cases (100%)**: normal/no finding, valid seeded defect citation, ambiguous/abstention plumbing, invalid citation, and model failure. Its narrower measures were **2/2 citation decisions correct** and **1/1 simulated model failures reported as failure**. These are integration/guardrail checks, not AI quality results.

A separate labeled AI evaluation runner is ready in `scripts/evaluate_ai.py`. It sends three synthetic cases to OpenAI and records line-match precision, known-defect coverage, false-positive case rate, and latency in `evaluation/latest_ai_results.json`. **No live AI metrics are reported yet:** this environment has no `OPENAI_API_KEY`, and this project folder has no GitHub remote. Line-match metrics are only proxies; a human must confirm that each finding’s claim is actually correct before reporting semantic precision. Reviewer effort/time saved still requires a human comparison study.

## Test-set coverage

The local guardrail set covers a normal change, seeded early-return defect, ambiguous change with no candidate (abstention plumbing only), stale/context-line citation, and model outage. Unit tests additionally cover added-line parsing (including source lines beginning with plus signs), file/line validation, incomplete findings, structured model response parsing, safe comment mode, and duplicate-review markers. The AI quality set contains a safe normal change, a token-expiration defect, and an ambiguous normalization change. It does not yet cover large real-world PRs, multiple languages, semantic false positives at valid changed lines, deletions, rename edge cases, or human review time.

## Team contributions and responsibilities

| Team member | Responsibility from the deck | Deliverable |
|---|---|---|
| Apish Rana | Agent review logic: diff-to-finding flow, review prompt, structured findings, summary wording | Reviewer module and sample output |
| Ayush Kumar | GitHub Action integration: PR events, permissions, diff retrieval, review-comment posting | Action completes a test PR review |
| Shresth Nanwani | Evidence checks and evaluation: changed-line validation, labeled cases, false-alarm tracking | Validator and evaluation results |
| Shaaz Hemani | Security, test cases, and demo: permissions, failure paths, setup instructions, demo PR | Safe demo setup, README, walkthrough |

The local implementation now includes the reviewer, OpenAI client, GitHub client, workflow, evidence gate, evaluation runners, and a `gh` script that can create a private demo repository and open a known-bug PR. Its dry-run builds the demo locally without GitHub side effects. Remaining project-level work is to add the OpenAI key as a repository Actions secret, install the workflow in the intended GitHub repository, run a real test PR, and update this report with the resulting labeled AI metrics.
