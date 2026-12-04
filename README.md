# Groundwork AI GitHub PR Reviewer

Groundwork reviews GitHub pull requests with OpenAI, GPT-6 Luna by default, searches the PR-head tree for related test files, checks GitHub check-run summaries, and posts only evidence-gated inline comments. It never approves, requests changes, or merges. A maintainer owns the merge decision.

## What happens on a pull request

1. GitHub Actions starts on PR open, update, or reopen.
2. The action reads the diff and changed files through GitHub's API, retrieves changed-file context and similarly named tests from the PR head, and reads available check summaries.
3. OpenAI proposes likely correctness issues as structured JSON. Repository text is treated as untrusted input, and the reviewer is instructed to abstain when evidence is weak.
4. The evidence gate checks each candidate file and added line against the actual diff. Invalid candidates are withheld.
5. The action posts one GitHub review with inline comments and a summary. The review event is `COMMENT`; it cannot merge or approve.
6. A GitHub or OpenAI error fails the action. The workflow does not publish a clean review on failure.

The action checks out only the trusted base commit and does not execute pull request code. `pull_request_target` is used so fork PRs can be read and commented on; use this workflow only with the checked-in trusted action and never add a checkout or execution of the PR head.

## Configure GitHub Actions

1. Copy `.github/workflows/groundwork-pr-review.yml` into the target repository's `.github/workflows/` directory and commit it to the default branch.
2. In repository Settings → Secrets and variables → Actions, create the repository secret `OPENAI_API_KEY`.
3. Optionally set the repository variable `OPENAI_MODEL` to another model enabled for your OpenAI API project. The default is `gpt-6-luna`, a cost-efficient model with structured output support. The reviewer caps each request at 100,000 input characters and 4,096 completion tokens; model usage is billed by tokens.
4. Ensure Actions are enabled and that the repository/organization permits the workflow's requested `pull-requests: write` and `checks: read` permissions.
5. Open or update a test PR. The workflow runs for `opened`, `synchronize`, and `reopened` events. Inspect the Actions run and review comments.

The workflow requires `contents: read`, `checks: read`, and `pull-requests: write`. Fork PR diffs and relevant source/test context are sent to OpenAI for inference when the secret is available. Do not add credentials to source files or event payloads. A PR that exceeds configured size limits, contains a file without a text patch, or has inaccessible context fails closed instead of receiving a clean review.

## Local use

```sh
cd /Users/apishrana/Desktop/AI
PYTHONPATH=src python3 -m groundwork_pr_reviewer
```

To run a real local PR review, export `GITHUB_TOKEN`, `GITHUB_REPOSITORY=owner/repo`, `OPENAI_API_KEY`, and `GITHUB_EVENT_PATH` pointing to a GitHub Actions-style event JSON containing a pull request number. Then run:

```sh
PYTHONPATH=src python3 -m groundwork_pr_reviewer.action
```

The token needs pull-request read/write, contents read, and checks read access for the repository. Keep the token in a secure environment variable; never put it in a command argument or commit it.

## Evaluate

Offline unit tests and evidence-gate cases do not call OpenAI:

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 scripts/evaluate.py
```

The labeled AI evaluation sends only the synthetic fixtures in `evaluation/ai_cases.json` to OpenAI and writes detailed results to `evaluation/latest_ai_results.json`:

```sh
PYTHONPATH=src python3 scripts/evaluate_ai.py
```

It reports line-match precision, known-defect coverage, false-positive case rate, and latency. Line matching is a proxy for correctness; inspect the generated findings against the fixture labels before reporting semantic precision. For a credible project result, expand the labeled set and have a human verify each finding and abstention.

See [report.md](report.md) for architecture, current implementation status, evaluation results, team workstreams, guardrails, and test-set coverage.

## Create a GitHub test PR with `gh`

`gh` is installed and authenticated before running this. The script defaults to a **private** repository, copies the reviewer project into it, places the workflow on `main`, then opens a PR that adds an early success return before a token-expiration check. It does not upload an OpenAI key.

```sh
scripts/create_gh_demo_pr.sh --dry-run
scripts/create_gh_demo_pr.sh
```

The first command builds and displays the local demo diff without using GitHub. The second creates a timestamped private repository under your GitHub account, pushes the project, and opens the test PR. To choose a name, use `--repo OWNER/NAME`; `--public` is available only when you deliberately want a public demo repo. Add `OPENAI_API_KEY` in that repository's Actions secrets before rerunning the failed workflow.

## GitHub reviewer demo

This repository includes a small token-validation example. The demo PR inserts an
early success return before the expiration check; the reviewer should flag that
changed line and explain that expired tokens may be accepted. The test file gives
repository context; the reviewer workflow does not execute pull request code.
