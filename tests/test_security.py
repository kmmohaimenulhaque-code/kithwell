"""Security tests: logger redaction, sanitizer, rate limiter, updater, scribe guardrails."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from server.core.scribe import summarize_visit
from server.security.auto_updater import APP_VERSION, sign_manifest, verify_manifest
from server.security.logger import _redact
from server.security.rate_limiter import SlidingWindowRateLimiter
from server.security.sanitizer import check_json_limits, sanitize_string, safe_path


class TestLogger(unittest.TestCase):
    def test_redacts_email_and_ssn(self):
        out = _redact("contact a@example.com ssn 123-45-6789")
        self.assertNotIn("a@example.com", out)
        self.assertNotIn("123-45-6789", out)
        self.assertIn("[REDACTED_EMAIL]", out)
        self.assertIn("[REDACTED_SSN]", out)

    def test_redacts_api_key(self):
        out = _redact("key sk-abcdefghij1234567890")
        self.assertNotIn("sk-abcdefghij", out)


class TestSanitizer(unittest.TestCase):
    def test_strips_script_tags(self):
        out = sanitize_string("<script>alert(1)</script>hello")
        self.assertNotIn("<script>", out)
        self.assertIn("hello", out)

    def test_json_limits(self):
        self.assertTrue(check_json_limits({"a": [1, 2]}))
        deep = 1
        for _ in range(15):
            deep = {"a": deep}
        self.assertFalse(check_json_limits(deep))

    def test_safe_path_blocks_traversal(self):
        self.assertIsNone(safe_path(ROOT / "web", "../server/app.py"))
        self.assertIsNotNone(safe_path(ROOT / "web", "index.html"))


class TestRateLimiter(unittest.TestCase):
    def test_blocks_after_limit(self):
        limiter = SlidingWindowRateLimiter(max_requests=2, window_seconds=60)
        self.assertTrue(limiter.allow("1.2.3.4")[0])
        self.assertTrue(limiter.allow("1.2.3.4")[0])
        self.assertFalse(limiter.allow("1.2.3.4")[0])


class TestAutoUpdater(unittest.TestCase):
    def test_version_and_roundtrip(self):
        self.assertEqual(APP_VERSION, "0.1.0")
        manifest = sign_manifest({"app": "kithwell", "version": "0.1.0"})
        self.assertTrue(verify_manifest(manifest))
        tampered = dict(manifest)
        tampered["version"] = "9.9.9"
        self.assertFalse(verify_manifest(tampered))
        self.assertFalse(verify_manifest({"app": "kithwell"}))


class TestScribeGuardrails(unittest.TestCase):
    def test_emergency(self):
        result = summarize_visit("Patient has severe chest pain right now.")
        self.assertEqual(result["kind"], "emergency")
        self.assertIn("911", result["summary"])

    def test_clinical_advice_refusal(self):
        result = summarize_visit("Should I stop taking warfarin?")
        self.assertEqual(result["kind"], "clinical_advice_refusal")

    def test_extractive_only(self):
        notes = "The doctor reviewed blood pressure. The pharmacy will deliver on Friday. Transport is booked."
        result = summarize_visit(notes)
        self.assertEqual(result["kind"], "extractive_summary")
        for sentence in result["sentences"]:
            self.assertIn(sentence, notes)


if __name__ == "__main__":
    unittest.main()
