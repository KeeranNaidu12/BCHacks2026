from flask import current_app

from app.sms.base import SMSError, SMSProvider


def get_provider() -> SMSProvider:
    """The provider named by SMS_PROVIDER, built once per app."""
    cache = current_app.extensions.setdefault("sms_providers", {})
    name = current_app.config.get("SMS_PROVIDER", "mock")
    if name not in cache:
        if name == "twilio":
            from app.sms.twilio_provider import TwilioProvider

            cfg = current_app.config
            cache[name] = TwilioProvider(
                cfg["TWILIO_ACCOUNT_SID"], cfg["TWILIO_AUTH_TOKEN"], cfg["TWILIO_FROM_NUMBER"]
            )
        elif name == "mock":
            from app.sms.mock_provider import MockProvider

            cache[name] = MockProvider()
        else:
            raise RuntimeError(f"Unknown SMS_PROVIDER {name!r}. Use 'twilio' or 'mock'.")
    return cache[name]


__all__ = ["get_provider", "SMSError", "SMSProvider"]
