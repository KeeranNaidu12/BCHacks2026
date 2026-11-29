"""A captain's groups (streets or neighbourhoods) as a JSON API for the React frontend.

Residents join a group by entering its join keyword at /join, so keywords are unique across
all groups. They also can't be a word the SMS side already reacts to, so a keyword never
gets mistaken for a reply if texting to join is added later.
Every request that changes data must send the X-CSRFToken header (see app/auth/routes.py).

Sub-captains: a captain can add other FireWatch captains to help run a group. They see it in
their list (role "subcaptain") and can run check-ins, but only the captain edits or deletes the
group or changes who its sub-captains are.
"""
import re

from flask import Blueprint, jsonify, request
from flask_login import current_user, login_required
from sqlalchemy import exists, func, or_, select
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import Event, Group, Household, SubCaptain, User
from app.parser import AWAY_WORDS, HELP_WORDS, SAFE_WORDS
from app.security import require_group_access, require_group_owner

bp = Blueprint("groups", __name__, url_prefix="/api/groups")

NAME_MAX = 120
KEYWORD_PATTERN = re.compile(r"[A-Z0-9]{3,20}")
# Twilio's opt-out / opt-in / help words. Twilio answers these itself before our webhook sees them.
CARRIER_KEYWORDS = {"STOP", "STOPALL", "UNSUBSCRIBE", "CANCEL", "END", "QUIT", "START", "UNSTOP", "YES", "NO", "INFO"}
# Plus every word app/parser.py reads as a check-in reply, so a join can't be mistaken for one.
RESERVED_KEYWORDS = CARRIER_KEYWORDS | {word.upper() for word in SAFE_WORDS | HELP_WORDS | AWAY_WORDS}
_KEYWORD_TAKEN = "Another group already uses that keyword. Try adding your street number."


def _household_count(group_id):
    """Number of households. Pass a group id, or Group.id to count per row in a list query."""
    return select(func.count(Household.id)).where(Household.group_id == group_id).scalar_subquery()


def _check_in_active(group_id):
    """Whether a check-in is running. Takes a group id or Group.id, like _household_count."""
    return exists().where(Event.group_id == group_id, Event.ended_at.is_(None))


def _group_json(group: Group, household_count: int, check_in_active: bool) -> dict:
    return {
        "id": group.id,
        "name": group.name,
        "joinKeyword": group.join_keyword,
        "householdCount": household_count,
        "checkInActive": check_in_active,
        "createdAt": group.created_at.isoformat(),
        "role": "captain" if group.captain_id == current_user.id else "subcaptain",
    }


def _group_with_stats(group: Group) -> dict:
    count, active = db.session.execute(select(_household_count(group.id), _check_in_active(group.id))).one()
    return _group_json(group, count, active)


def _validate(payload: dict, group_id: int | None = None) -> tuple[dict, dict]:
    """Return (clean values, errors). Errors use the JSON field names, like the auth API."""
    errors: dict[str, list[str]] = {}
    name = payload.get("name")
    name = " ".join(name.split()) if isinstance(name, str) else ""
    if not name:
        errors["name"] = ["Give your group a name, like Maple Street."]
    elif len(name) > NAME_MAX:
        errors["name"] = [f"Keep the name under {NAME_MAX} characters."]

    keyword = payload.get("joinKeyword")
    keyword = keyword.strip().upper() if isinstance(keyword, str) else ""
    if not KEYWORD_PATTERN.fullmatch(keyword):
        errors["joinKeyword"] = ["Use 3 to 20 letters or numbers with no spaces, like MAPLE."]
    elif keyword in RESERVED_KEYWORDS:
        errors["joinKeyword"] = ["That word is used for replies during a check-in. Pick another keyword."]
    else:
        taken = select(Group.id).where(Group.join_keyword == keyword)
        if group_id is not None:
            taken = taken.where(Group.id != group_id)
        if db.session.scalar(taken) is not None:
            errors["joinKeyword"] = [_KEYWORD_TAKEN]

    return {"name": name, "join_keyword": keyword}, errors


def _save():
    """Commit, or return the error response if a keyword was taken a moment ago."""
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify(errors={"joinKeyword": [_KEYWORD_TAKEN]}), 400
    return None


@bp.get("")
@login_required
def list_groups():
    rows = db.session.execute(
        select(Group, _household_count(Group.id), _check_in_active(Group.id))
        .where(or_(
            Group.captain_id == current_user.id,
            Group.id.in_(select(SubCaptain.group_id).where(SubCaptain.user_id == current_user.id)),
        ))
        .order_by(Group.created_at, Group.id)
    ).all()
    return jsonify(groups=[_group_json(group, count, is_active) for group, count, is_active in rows])


@bp.post("")
@login_required
def create_group():
    values, errors = _validate(request.get_json(silent=True) or {})
    if errors:
        return jsonify(errors=errors), 400
    group = Group(name=values["name"], join_keyword=values["join_keyword"], captain_id=current_user.id)
    db.session.add(group)
    if (failed := _save()) is not None:
        return failed
    return jsonify(group=_group_json(group, 0, False)), 201


@bp.get("/<int:group_id>")
@login_required
def get_group(group_id: int):
    group = require_group_owner(group_id)
    return jsonify(group=_group_with_stats(group))


@bp.put("/<int:group_id>")
@login_required
def update_group(group_id: int):
    group = require_group_owner(group_id)
    values, errors = _validate(request.get_json(silent=True) or {}, group_id=group.id)
    if errors:
        return jsonify(errors=errors), 400
    group.name = values["name"]
    group.join_keyword = values["join_keyword"]
    if (failed := _save()) is not None:
        return failed
    return jsonify(group=_group_with_stats(group))


@bp.delete("/<int:group_id>")
@login_required
def delete_group(group_id: int):
    """Deletes the group and its households and contacts. Blocked during a check-in."""
    group = require_group_owner(group_id)
    if db.session.scalar(select(_check_in_active(group.id))):
        return jsonify(error="End the check-in with All clear before deleting this group."), 409
    db.session.delete(group)
    db.session.commit()
    return "", 204


# ---------- Sub-captains ----------


def _sub_captain_json(sub: SubCaptain) -> dict:
    return {"userId": sub.user_id, "name": sub.user.name, "email": sub.user.email,
            "addedAt": sub.created_at.isoformat()}


@bp.get("/<int:group_id>/subcaptains")
@login_required
def list_sub_captains(group_id: int):
    group = require_group_owner(group_id)
    subs = sorted(group.sub_captains, key=lambda sub: sub.user.name.casefold())
    return jsonify(subCaptains=[_sub_captain_json(sub) for sub in subs])


@bp.post("/<int:group_id>/subcaptains")
@login_required
def add_sub_captain(group_id: int):
    """Add another FireWatch captain by email. They need an account first."""
    group = require_group_owner(group_id)
    email = (request.get_json(silent=True) or {}).get("email")
    email = email.strip().lower() if isinstance(email, str) else ""
    if "@" not in email:
        return jsonify(errors={"email": ["Enter their email address."]}), 400
    user = db.session.scalar(select(User).where(User.email == email))
    if user is None:
        return jsonify(errors={"email": [
            "No FireWatch captain has that email. Ask them to sign up first, then add them."]}), 400
    if user.id == group.captain_id:
        return jsonify(errors={"email": ["That's you: you're already this group's captain."]}), 400
    if any(sub.user_id == user.id for sub in group.sub_captains):
        return jsonify(errors={"email": ["They're already a sub-captain of this group."]}), 400
    sub = SubCaptain(group=group, user=user)
    db.session.add(sub)
    try:
        db.session.commit()
    except IntegrityError:  # added twice at the same moment
        db.session.rollback()
        return jsonify(errors={"email": ["They're already a sub-captain of this group."]}), 400
    return jsonify(subCaptain=_sub_captain_json(sub)), 201


@bp.delete("/<int:group_id>/subcaptains/<int:user_id>")
@login_required
def remove_sub_captain(group_id: int, user_id: int):
    """The captain removes a sub-captain, or a sub-captain steps down themselves."""
    group = require_group_access(group_id)
    if group.captain_id != current_user.id and user_id != current_user.id:
        return jsonify(error="Not found."), 404
    sub = db.session.scalar(
        select(SubCaptain).where(SubCaptain.group_id == group.id, SubCaptain.user_id == user_id)
    )
    if sub is None:
        return jsonify(error="Not found."), 404
    db.session.delete(sub)
    db.session.commit()
    return "", 204
