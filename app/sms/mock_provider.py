import logging
import uuid

from app.sms.base import SMSProvider

log = logging.getLogger(__name__)


class MockProvider(SMSProvider):
    """Records texts instead of sending them. For dev, tests and the load test.

    Accepts every inbound request, so you can fake replies with curl.
    Never deploy with SMS_PROVIDER=mock.
    """

    name = "mock"
    sent: list[dict] = []  # shared across instances so tests can inspect it

    def send(self, to: str, body: str) -> str:
        sid = "MOCK" + uuid.uuid4().hex[:30]
        self.sent.append({"to": to, "body": body, "sid": sid})
        log.info("[mock sms] to=%s body=%r", to[:-4] + "****", body)
        return sid

    def validate_request(self, url: str, params: dict, signature: str) -> bool:
        return True
