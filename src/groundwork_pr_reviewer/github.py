"""Minimal GitHub REST client for PR context and review publication."""

from __future__ import annotations

import base64
import json
from pathlib import PurePosixPath
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from .models import Finding

API_ROOT = "https://api.github.com"
API_VERSION = "2026-03-10"
MAX_DIFF_CHARS = 60_000
MAX_CONTEXT_CHARS = 35_000


class GitHubError(RuntimeError):
    """GitHub API failure safe to display in Actions logs."""


class GitHubClient:
    def __init__(self, token: str, timeout: int = 30):
        if not token:
            raise GitHubError("GITHUB_TOKEN is not configured")
        self._token = token
        self.timeout = timeout

    def _request(self, path: str, *, method: str = "GET", payload: dict | None = None):
        body = json.dumps(payload).encode() if payload is not None else None
        request = Request(
            f"{API_ROOT}{path}",
            data=body,
            method=method,
            headers={
                "Authorization": f"Bearer {self._token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": API_VERSION,
                "User-Agent": "groundwork-pr-reviewer",
                "Content-Type": "application/json",
            },
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                raw = response.read()
        except HTTPError as exc:
            raise GitHubError(f"GitHub API request failed with HTTP {exc.code}") from None
        except (URLError, TimeoutError, OSError):
            raise GitHubError("GitHub API request failed or timed out") from None
        if not raw:
            return None
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            raise GitHubError("GitHub returned an invalid API response") from None

    @staticmethod
    def _repo(owner: str, repo: str) -> str:
        return f"/repos/{quote(owner, safe='')}/{quote(repo, safe='')}"

    def get_pull(self, owner: str, repo: str, number: int) -> dict:
        result = self._request(f"{self._repo(owner, repo)}/pulls/{number}")
        if not isinstance(result, dict):
            raise GitHubError("GitHub returned an invalid pull request")
        return result

    def list_pull_files(self, owner: str, repo: str, number: int) -> list[dict]:
        files: list[dict] = []
        for page in range(1, 31):
            query = urlencode({"per_page": 100, "page": page})
            result = self._request(
                f"{self._repo(owner, repo)}/pulls/{number}/files?{query}"
            )
            if not isinstance(result, list):
                raise GitHubError("GitHub returned an invalid pull request file list")
            files.extend(result)
            if len(result) < 100:
                break
        if len(files) >= 3000:
            raise GitHubError("Pull request exceeds GitHub's file-list limit")
        if not files:
            raise GitHubError("Pull request contains no reviewable files")
        return files

    def build_diff(self, files: list[dict]) -> str:
        sections: list[str] = []
        for item in files:
            path = item.get("filename")
            patch = item.get("patch")
            if not isinstance(path, str) or not isinstance(patch, str):
                raise GitHubError("A changed file has no text patch; refusing partial review")
            old_path = item.get("previous_filename", path)
            old_header = "/dev/null" if item.get("status") == "added" else f"a/{old_path}"
            new_header = "/dev/null" if item.get("status") == "removed" else f"b/{path}"
            section = (
                f"diff --git a/{old_path} b/{path}\n"
                f"--- {old_header}\n+++ {new_header}\n{patch}"
            )
            sections.append(section)
        diff = "\n".join(sections)
        if len(diff) > MAX_DIFF_CHARS:
            raise GitHubError("Pull request diff exceeds the configured review size limit")
        return diff

    def _repo_tree(self, owner: str, repo: str, sha: str) -> list[str]:
        path = f"{self._repo(owner, repo)}/git/trees/{quote(sha, safe='')}?recursive=1"
        result = self._request(path)
        if not isinstance(result, dict) or not isinstance(result.get("tree"), list):
            raise GitHubError("GitHub returned an invalid repository tree")
        if result.get("truncated"):
            raise GitHubError("Repository tree search was truncated; refusing partial context")
        return [item["path"] for item in result["tree"] if item.get("type") == "blob"]

    def _file_text(self, owner: str, repo: str, path: str, ref: str) -> str:
        encoded_path = quote(path, safe="/")
        query = urlencode({"ref": ref})
        result = self._request(f"{self._repo(owner, repo)}/contents/{encoded_path}?{query}")
        if not isinstance(result, dict) or result.get("encoding") != "base64":
            raise GitHubError(f"Could not read repository context for {path}")
        try:
            return base64.b64decode(result["content"]).decode("utf-8", errors="replace")
        except (KeyError, ValueError):
            raise GitHubError(f"Could not decode repository context for {path}") from None

    def repository_context(self, pr: dict, files: list[dict]) -> str:
        head = pr.get("head", {})
        head_repo = head.get("repo") or {}
        sha = head.get("sha")
        full_name = head_repo.get("full_name")
        if not sha or not full_name or "/" not in full_name:
            raise GitHubError("Pull request head repository is unavailable")
        owner, repo = full_name.split("/", 1)
        tree = self._repo_tree(owner, repo, sha)
        chunks: list[str] = []
        remaining = MAX_CONTEXT_CHARS

        changed_paths = [item["filename"] for item in files]
        for item in files:
            if item.get("status") == "removed" or remaining <= 0:
                continue
            path = item["filename"]
            text = self._file_text(owner, repo, path, sha)
            if len(text) > remaining:
                text = text[:remaining]
            chunks.append(f"### Changed file at PR head: {path}\n{text}")
            remaining -= len(text)

        changed_stems = {PurePosixPath(path).stem.lower() for path in changed_paths}
        test_paths = [
            path for path in tree
            if path not in changed_paths
            and any(token in PurePosixPath(path).name.lower() for token in ("test", "spec"))
            and any(stem and stem in PurePosixPath(path).name.lower() for stem in changed_stems)
        ][:5]
        for path in test_paths:
            if remaining <= 0:
                break
            text = self._file_text(owner, repo, path, sha)
            if len(text) > min(8000, remaining):
                text = text[: min(8000, remaining)]
            chunks.append(f"### Related test at PR head: {path}\n{text}")
            remaining -= len(text)

        return "\n\n".join(chunks)

    def check_summary(self, owner: str, repo: str, sha: str) -> str:
        path = f"{self._repo(owner, repo)}/commits/{quote(sha, safe='')}/check-runs?per_page=30"
        result = self._request(path)
        if not isinstance(result, dict) or not isinstance(result.get("check_runs"), list):
            raise GitHubError("GitHub returned an invalid check-run response")
        runs = result["check_runs"]
        if not runs:
            return "No GitHub check runs are reported for this commit."
        lines = [
            f"- {run.get('name', 'unnamed check')}: status={run.get('status')}, conclusion={run.get('conclusion') or 'pending'}"
            for run in runs[:20]
        ]
        return "GitHub check summaries (not executed by this reviewer):\n" + "\n".join(lines)

    def has_review_for_commit(self, owner: str, repo: str, number: int, sha: str) -> bool:
        path = f"{self._repo(owner, repo)}/pulls/{number}/reviews?per_page=100"
        result = self._request(path)
        if not isinstance(result, list):
            raise GitHubError("GitHub returned an invalid review list")
        marker = f"<!-- groundwork-review:{sha} -->"
        return any(marker in (review.get("body") or "") for review in result)

    def create_review(
        self,
        owner: str,
        repo: str,
        number: int,
        sha: str,
        body: str,
        findings: tuple[Finding, ...],
    ) -> dict:
        comments = [
            {
                "path": finding.file_path,
                "line": finding.line,
                "side": "RIGHT",
                "body": f"**{finding.title.strip()}**\n\n{finding.explanation.strip()}",
            }
            for finding in findings
        ]
        return self._request(
            f"{self._repo(owner, repo)}/pulls/{number}/reviews",
            method="POST",
            payload={"commit_id": sha, "body": body, "event": "COMMENT", "comments": comments},
        )
