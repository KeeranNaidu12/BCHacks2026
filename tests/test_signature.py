"""Nobody but Twilio can post a reply. Runs without a database or Redis."""
import unittest

from twilio.request_validator import RequestValidator

from app import create_app
from app.sms.twilio_provider import TwilioProvider

TOKEN = "test-auth-token"
URL = "https://example.ngrok-free.app/sms/inbound"
PARAMS = {"From": "+12505550100", "Body": "SAFE", "MessageSid": "SM123"}


class ProviderSignatureTests(unittest.TestCase):
    def setUp(self):
        self.provider = TwilioProvider("ACtest", TOKEN, "+12505550000")
        self.good = RequestValidator(TOKEN).compute_signature(URL, PARAMS)

    def test_valid_signature_accepted(self):
        self.assertTrue(self.provider.validate_request(URL, PARAMS, self.good))

    def test_missing_signature_rejected(self):
        self.assertFalse(self.provider.validate_request(URL, PARAMS, ""))

    def test_tampered_body_rejected(self):
        forged = dict(PARAMS, Body="HELP")
        self.assertFalse(self.provider.validate_request(URL, forged, self.good))

    def test_wrong_token_rejected(self):
        other = RequestValidator("someone-else").compute_signature(URL, PARAMS)
        self.assertFalse(self.provider.validate_request(URL, PARAMS, other))

    def test_http_url_does_not_match_https(self):
        # Why TRUST_PROXY=true matters behind ngrok.
        self.assertFalse(self.provider.validate_request(URL.replace("https", "http"), PARAMS, self.good))


class WebhookSignatureTests(unittest.TestCase):
    def setUp(self):
        app = create_app({
            "TESTING": True,
            "SMS_PROVIDER": "twilio",
            "TWILIO_ACCOUNT_SID": "ACtest",
            "TWILIO_AUTH_TOKEN": TOKEN,
            "RATELIMIT_ENABLED": False,
            "RATELIMIT_STORAGE_URI": "memory://",
        })
        self.client = app.test_client()

    def test_unsigned_post_is_forbidden(self):
        self.assertEqual(self.client.post("/sms/inbound", data=PARAMS).status_code, 403)

    def test_bad_signature_is_forbidden(self):
        resp = self.client.post("/sms/inbound", data=PARAMS, headers={"X-Twilio-Signature": "nope"})
        self.assertEqual(resp.status_code, 403)


if __name__ == "__main__":
    unittest.main()
