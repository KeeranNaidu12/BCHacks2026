from twilio.base.exceptions import TwilioRestException
from twilio.request_validator import RequestValidator
from twilio.rest import Client

from app.sms.base import SMSError, SMSProvider


class TwilioProvider(SMSProvider):
    name = "twilio"

    def __init__(self, account_sid: str, auth_token: str, from_number: str):
        if not auth_token:
            raise RuntimeError("TWILIO_AUTH_TOKEN is empty. Set it in .env or use SMS_PROVIDER=mock.")
        self._client = Client(account_sid, auth_token) if account_sid else None
        self._validator = RequestValidator(auth_token)
        self._from = from_number

    def send(self, to: str, body: str) -> str:
        if self._client is None or not self._from:
            raise SMSError("TWILIO_ACCOUNT_SID or TWILIO_FROM_NUMBER is empty")
        try:
            # Twilio queues anything over the number's send rate, so no throttling here.
            return self._client.messages.create(to=to, from_=self._from, body=body).sid
        except TwilioRestException as exc:
            raise SMSError(f"Twilio {exc.code}: {exc.msg}") from exc

    def validate_request(self, url: str, params: dict, signature: str) -> bool:
        if not signature:
            return False
        return self._validator.validate(url, params, signature)
