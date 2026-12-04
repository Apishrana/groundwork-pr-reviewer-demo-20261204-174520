"""Run a small local evidence-gate demonstration."""

from .models import Finding
from .review import review_candidates


def main() -> None:
    diff = """diff --git a/session.py b/session.py
--- a/session.py
+++ b/session.py
@@ -1,2 +1,3 @@
 def validate(token):
+    return \"valid\"
     if token.expired:
"""
    candidate = Finding(
        file_path="session.py",
        line=2,
        title="Potential token validation bypass",
        explanation="This returns success before the expiration check runs.",
    )
    result = review_candidates(diff, [candidate])
    print(f"Review status: {result.status}")
    for finding in result.findings:
        print(f"{finding.file_path}:{finding.line}: {finding.title}")
        print(f"  {finding.explanation}")


if __name__ == "__main__":
    main()
