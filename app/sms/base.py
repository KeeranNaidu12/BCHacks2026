"""The interface every SMS provider implements, so Twilio can be swapped for the mock."""
from abc import ABC, abstractmethod


class SMSError(Exception):
    """Sending failed. The worker marks the message as failed and moves on."""


class SMSProvider(ABC):
    name = "base"

    @abstractmethod
    def send(self, to: str, body: str) -> str:
        """Send one text. Returns the provider's message id."""

    @abstractmethod
    def validate_request(self, url: str, params: dict, signature: str) -> bool:
        """True if an inbound webhook request really came from the provider."""
