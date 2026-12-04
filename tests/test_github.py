import unittest
from unittest.mock import patch

from groundwork_pr_reviewer.github import GitHubClient, GitHubError
from groundwork_pr_reviewer.models import Finding


class GitHubClientTests(unittest.TestCase):
    def setUp(self):
        self.client = GitHubClient("test-token")

    def test_build_diff_produces_file_headers_for_evidence_gate(self):
        diff = self.client.build_diff([{
            "filename": "session.py",
            "status": "modified",
            "patch": "@@ -1 +1,2 @@\n before\n+added\n",
        }])
        self.assertIn("+++ b/session.py", diff)
        self.assertIn("+added", diff)

    def test_missing_patch_fails_closed_instead_of_reviewing_partial_diff(self):
        with self.assertRaises(GitHubError):
            self.client.build_diff([{"filename": "archive.bin", "status": "modified"}])

    def test_create_review_posts_comment_only_not_approval_or_changes_requested(self):
        finding = Finding("session.py", 2, "Potential bug", "Returns too early.")
        with patch.object(self.client, "_request", return_value={"id": 4}) as send:
            result = self.client.create_review("owner", "repo", 7, "abc", "summary", (finding,))
        self.assertEqual(result, {"id": 4})
        payload = send.call_args.kwargs["payload"]
        self.assertEqual(payload["event"], "COMMENT")
        self.assertEqual(payload["comments"][0]["line"], 2)
        self.assertEqual(payload["comments"][0]["side"], "RIGHT")

    def test_review_body_contains_marker_for_duplicate_protection(self):
        with patch.object(self.client, "_request", return_value=[{"body": "<!-- groundwork-review:abc -->"}]) as request:
            result = self.client.has_review_for_commit("owner", "repo", 7, "abc")
        self.assertTrue(result)
        self.assertIn("/pulls/7/reviews", request.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
