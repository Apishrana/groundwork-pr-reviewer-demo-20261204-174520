"""GitHub Actions entry point for reviewing a pull request."""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

from .github import GitHubClient
from .openai import OpenAIReviewModel
from .review import review_candidates


def _review_body(summary: str, sha: str, finding_count: int, rejected_count: int) -> str:
    marker = f"<!-- groundwork-review:{sha} -->"
    text = summary.strip() or "Review completed."
    if finding_count:
        status = f"Posted {finding_count} evidence-backed finding(s) as inline comments."
    else:
        status = "No evidence-backed findings were posted; this is not an approval."
    if rejected_count:
        status += f" Withheld {rejected_count} candidate(s) that failed the changed-line evidence check."
    return f"{marker}\n## Groundwork AI review\n\n{text}\n\n{status}\n\nA maintainer makes the merge decision."


def run_review(event: dict, env: dict[str, str] | None = None) -> str:
    env = env or os.environ
    repository = env.get("GITHUB_REPOSITORY", "")
    if "/" not in repository:
        raise RuntimeError("GITHUB_REPOSITORY must be owner/repository")
    owner, repo = repository.split("/", 1)
    try:
        number = int(event["pull_request"]["number"])
    except (KeyError, TypeError, ValueError):
        raise RuntimeError("GitHub event does not contain a pull request number") from None

    github = GitHubClient(env.get("GITHUB_TOKEN", ""))
    pr = github.get_pull(owner, repo, number)
    head = pr.get("head", {})
    sha = head.get("sha")
    head_repo = head.get("repo") or {}
    head_full_name = head_repo.get("full_name", "")
    if not isinstance(sha, str) or not sha or "/" not in head_full_name:
        raise RuntimeError("Pull request head commit or repository is unavailable")

    if github.has_review_for_commit(owner, repo, number, sha):
        return f"Review already exists for commit {sha}; skipped duplicate posting."

    files = github.list_pull_files(owner, repo, number)
    diff = github.build_diff(files)
    context = github.repository_context(pr, files)
    check_owner, check_repo = head_full_name.split("/", 1)
    checks = github.check_summary(check_owner, check_repo, sha)

    model = OpenAIReviewModel.from_environment()
    summary, candidates = model.review(
        title=str(pr.get("title", "")),
        description=str(pr.get("body", "") or ""),
        diff=diff,
        repository_context=context,
        checks=checks,
    )
    result = review_candidates(diff, candidates, summary=summary)
    body = _review_body(summary, sha, len(result.findings), len(result.rejected))
    github.create_review(owner, repo, number, sha, body, result.findings)
    return (
        f"Review posted for {owner}/{repo}#{number}: "
        f"{len(result.findings)} finding(s), {len(result.rejected)} withheld."
    )


def main() -> int:
    try:
        event_path = Path(os.environ["GITHUB_EVENT_PATH"])
        event = json.loads(event_path.read_text())
        print(run_review(event))
        return 0
    except Exception as exc:
        message = re.sub(r"[\r\n]+", " ", str(exc))[:300]
        print(f"::error::Groundwork review failed: {message}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
