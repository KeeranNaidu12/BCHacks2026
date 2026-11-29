"""Phone number protection and group ownership checks.

Numbers are stored Fernet-encrypted (PHONE_ENC_KEY) and found by an HMAC-SHA256
of the E.164 form (PHONE_HASH_KEY), so we never decrypt to search.
"""
import hashlib
import hmac
import re

from cryptography.fernet import Fernet
from flask import abort, current_app, make_response
from flask_login import current_user
from sqlalchemy import select

from app.extensions import db, login_manager
from app.models import Group, SubCaptain


def require_group_owner(group: Group | int | None) -> Group:
    """Return the group if the logged-in captain runs it. Otherwise stop the request.

    Pass a Group (for example event.group) or a group id.
    Not logged in: 401. Missing group or someone else's group: 404, not 403,
    so we never confirm that another captain's group exists.
    """
    if not current_user.is_authenticated:
        abort(make_response(login_manager.unauthorized()))
    if isinstance(group, int):
        group = db.session.get(Group, group)
    if group is None or group.captain_id != current_user.id:
        abort(404)
    return group


def group_role(group: Group, user_id: int) -> str | None:
    """'captain', 'subcaptain', or None if this user doesn't help run the group."""
    if group.captain_id == user_id:
        return "captain"
    is_sub = db.session.scalar(
        select(SubCaptain.id).where(SubCaptain.group_id == group.id, SubCaptain.user_id == user_id)
    )
    return "subcaptain" if is_sub else None


def require_group_access(group: Group | int | None) -> Group:
    """Like require_group_owner, but the group's sub-captains are let in too.

    For running a check-in (dashboard, statuses, households to call). Changing the group,
    its households or its sub-captains stays with require_group_owner.
    """
    if not current_user.is_authenticated:
        abort(make_response(login_manager.unauthorized()))
    if isinstance(group, int):
        group = db.session.get(Group, group)
    if group is None or group_role(group, current_user.id) is None:
        abort(404)
    return group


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
