import unittest

from groundwork_pr_reviewer.diff import added_lines
from groundwork_pr_reviewer.evidence import validate_findings
from groundwork_pr_reviewer.models import Finding
from groundwork_pr_reviewer.review import review_candidates


DIFF = """diff --git a/session.py b/session.py
--- a/session.py
+++ b/session.py
@@ -1,3 +1,4 @@
 def validate(token):
+    return \"valid\"
     if token.expired:
         raise AuthError()
"""


class DiffEvidenceTests(unittest.TestCase):
    def test_tracks_added_lines_but_not_context_or_removed_lines(self):
        self.assertEqual(added_lines(DIFF), {"session.py": frozenset({2})})

    def test_counts_added_source_lines_that_begin_with_plus(self):
        diff = """diff --git a/operators.txt b/operators.txt
--- a/operators.txt
+++ b/operators.txt
@@ -1 +1,2 @@
-old value
+++ new value
"""
        self.assertEqual(added_lines(diff), {"operators.txt": frozenset({1})})

    def test_accepts_finding_on_added_line(self):
        finding = Finding("session.py", 2, "Potential bug", "Returns before expiration check.")
        decision = validate_findings(DIFF, [finding])
        self.assertEqual(decision.accepted, (finding,))
        self.assertEqual(decision.rejected, ())

    def test_rejects_context_or_stale_line(self):
        finding = Finding("session.py", 3, "Potential bug", "Unsupported location.")
        decision = validate_findings(DIFF, [finding])
        self.assertEqual(decision.accepted, ())
        self.assertEqual(len(decision.rejected), 1)

    def test_rejects_file_not_in_diff(self):
        finding = Finding("other.py", 2, "Potential bug", "Unsupported file.")
        self.assertEqual(len(validate_findings(DIFF, [finding]).rejected), 1)

    def test_rejects_incomplete_candidate(self):
        finding = Finding("session.py", 2, " ", "No title.")
        self.assertEqual(len(validate_findings(DIFF, [finding]).rejected), 1)

    def test_dependency_failure_is_not_a_clean_review(self):
        result = review_candidates(DIFF, [], failure="Model unavailable")
        self.assertEqual(result.status, "failed")
        self.assertFalse(result.is_clean)
        self.assertEqual(result.findings, ())

    def test_successful_empty_review_is_clean(self):
        result = review_candidates(DIFF, [])
        self.assertEqual(result.status, "completed")
        self.assertTrue(result.is_clean)


if __name__ == "__main__":
    unittest.main()
