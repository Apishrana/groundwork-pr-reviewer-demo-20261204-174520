import json
import unittest
from io import BytesIO
from unittest.mock import patch
from urllib.error import HTTPError

from groundwork_pr_reviewer.openai import DEFAULT_MODEL, OPENAI_URL, OpenAIError, OpenAIReviewModel
from groundwork_pr_reviewer.models import Finding


class FakeResponse:
    def __init__(self, value):
        self.value = value

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return json.dumps(self.value).encode()


class OpenAIClientTests(unittest.TestCase):
    def test_parses_structured_findings_and_uses_configured_model(self):
        api_result = {"choices": [{"message": {"content": json.dumps({
            "summary": "One likely defect.",
            "findings": [{"file_path": "session.py", "line": 2, "title": "Bypass", "explanation": "Returns too early."}],
        })}}]}
        client = OpenAIReviewModel("test-key", model="test-model")
        with patch("groundwork_pr_reviewer.openai.urlopen", return_value=FakeResponse(api_result)) as send:
            summary, findings = client.review(
                title="Test", description="", diff="+line", repository_context="", checks=""
            )
        self.assertEqual(summary, "One likely defect.")
        self.assertEqual(findings, [Finding("session.py", 2, "Bypass", "Returns too early.")])
        request = send.call_args.args[0]
        self.assertEqual(request.full_url, "https://api.openai.com/v1/chat/completions")
        payload = json.loads(request.data)
        self.assertEqual(payload["model"], "test-model")
        self.assertEqual(payload["response_format"]["type"], "json_schema")
        self.assertEqual(payload["reasoning_effort"], "none")
        self.assertEqual(payload["max_completion_tokens"], 4096)
        self.assertEqual(request.get_header("Authorization"), "Bearer test-key")

    def test_rejects_malformed_findings(self):
        api_result = {"choices": [{"message": {"content": '{"summary":"ok","findings":[{}]}'}}]}
        client = OpenAIReviewModel("test-key")
        with patch("groundwork_pr_reviewer.openai.urlopen", return_value=FakeResponse(api_result)):
            with self.assertRaises(OpenAIError):
                client.review(title="Test", description="", diff="", repository_context="", checks="")

    def test_empty_model_variable_uses_default(self):
        with patch.dict("os.environ", {"OPENAI_API_KEY": "test-key", "OPENAI_MODEL": ""}):
            client = OpenAIReviewModel.from_environment()
        self.assertEqual(client.model, DEFAULT_MODEL)

    def test_http_error_exposes_safe_provider_code_only(self):
        body = json.dumps({"error": {
            "message": "Model blocked. Never print this body or credentials.",
            "type": "permissions_error",
            "code": "model_permission_blocked_project",
        }}).encode()
        failure = HTTPError(OPENAI_URL, 403, "Forbidden", {}, BytesIO(body))
        client = OpenAIReviewModel("test-key")
        with patch("groundwork_pr_reviewer.openai.urlopen", side_effect=failure):
            with self.assertRaises(OpenAIError) as caught:
                client.review(title="Test", description="", diff="", repository_context="", checks="")
        self.assertIn("HTTP 403", str(caught.exception))
        self.assertIn("model_permission_blocked_project", str(caught.exception))
        self.assertNotIn("Never print this body", str(caught.exception))

    def test_missing_key_fails_before_request(self):
        with self.assertRaises(OpenAIError):
            OpenAIReviewModel("")


if __name__ == "__main__":
    unittest.main()
