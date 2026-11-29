"""Phone number protection: normalise, encrypt for storage, hash for lookup.

Numbers are stored Fernet-encrypted (PHONE_ENC_KEY) and found by an HMAC-SHA256
of the E.164 form (PHONE_HASH_KEY), so we never decrypt to search.
"""
import hashlib
import hmac
import re

from cryptography.fernet import Fernet
from flask import current_app


def normalise_phone(raw: str) -> str:
    """Return the number in E.164 form, e.g. +12505550123.

    North American numbers may be typed without +1. Raises ValueError if it
    doesn't look like a phone number.
    """
    raw = (raw or "").strip()
    digits = re.sub(r"\D", "", raw)
    if len(digits) == 10:
        return "+1" + digits
    if len(digits) == 11 and digits.startswith("1"):
        return "+" + digits
    if raw.startswith("+") and 8 <= len(digits) <= 15:
        return "+" + digits
    raise ValueError("Enter a phone number with area code, like 250-555-0123.")


def phone_hash(e164: str) -> str:
    key = current_app.config["PHONE_HASH_KEY"].encode()
    return hmac.new(key, e164.encode(), hashlib.sha256).hexdigest()


def encrypt_phone(e164: str) -> bytes:
    return Fernet(current_app.config["PHONE_ENC_KEY"].encode()).encrypt(e164.encode())


def decrypt_phone(token: bytes) -> str:
    return Fernet(current_app.config["PHONE_ENC_KEY"].encode()).decrypt(token).decode()
