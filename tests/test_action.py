import unittest

from groundwork_pr_reviewer.action import _review_body


class ActionTests(unittest.TestCase):
    def test_review_body_does_not_imply_approval(self):
        body = _review_body("No likely defect found.", "sha123", 0, 0)
        self.assertIn("not an approval", body)
        self.assertIn("maintainer makes the merge decision", body)
        self.assertIn("groundwork-review:sha123", body)

    def test_review_body_reports_suppressed_candidates(self):
        body = _review_body("Review summary", "sha123", 1, 2)
        self.assertIn("Posted 1 evidence-backed", body)
        self.assertIn("Withheld 2 candidate", body)


if __name__ == "__main__":
    unittest.main()
