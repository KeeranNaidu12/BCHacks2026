"""Households as a JSON API: residents join a group, captains see and manage their households.

Residents never have accounts. They join with the web form at /join using the keyword
their captain shared. Everything else here is for the group's captain only.
Every request that changes data must send the X-CSRFToken header (see app/auth/routes.py).
"""
from flask import Blueprint, jsonify, request
from flask_login import current_user, login_required
from geoalchemy2 import Geometry
from geoalchemy2.elements import WKTElement
from sqlalchemy import cast, exists, func, select
from sqlalchemy.exc import IntegrityError

from app.checkins import service as checkins
from app.extensions import db, limiter
from app.geocode import geocode
from app.models import Contact, Event, Group, Household
from app.security import (decrypt_phone, encrypt_phone, group_role, normalise_phone, phone_hash,
                          require_group_access, require_group_owner)

bp = Blueprint("households", __name__, url_prefix="/api")

ADDRESS_MAX = 200
NOTES_MAX = 500
NEEDS = {
    "needsMobility": "needs_mobility",
    "needsNoVehicle": "needs_no_vehicle",
    "hasPets": "has_pets",
    "needsMedicalEquipment": "needs_medical_equipment",
}
# Neutral on purpose: never confirm whether a number is already enrolled.
_PHONE_TAKEN = "We couldn't sign up this number. If you've joined before, ask your captain to update your details."


# ---------- Shared helpers ----------


def _point(lat_lng: tuple[float, float] | None):
    if lat_lng is None:
        return None
    lat, lng = lat_lng
    return WKTElement(f"POINT({lng} {lat})", srid=4326)


def _lat_lng_columns():
    point = cast(Household.location, Geometry(geometry_type="POINT", srid=4326))
    return func.ST_Y(point), func.ST_X(point)


def _household_json(household: Household, lat: float | None, lng: float | None) -> dict:
    main = next((c for c in household.contacts if not c.is_backup), None)
    backup = next((c for c in household.contacts if c.is_backup), None)
    return {
        "id": household.id,
        "groupId": household.group_id,
        "address": household.address,
        "lat": lat,
        "lng": lng,
        **{key: getattr(household, column) for key, column in NEEDS.items()},
        "hasPriorityNeeds": household.has_priority_needs,
        "notes": household.notes,
        "phone": decrypt_phone(main.phone_encrypted) if main else None,
        "backupPhone": decrypt_phone(backup.phone_encrypted) if backup else None,
        "optedOut": bool(main and main.opted_out),
        "createdAt": household.created_at.isoformat(),
    }


def _household_with_location(household: Household) -> dict:
    lat, lng = db.session.execute(select(*_lat_lng_columns()).where(Household.id == household.id)).one()
    return _household_json(household, lat, lng)


def _owned_household(household_id: int) -> Household:
    """The household, if the logged-in captain runs its group. Otherwise 404 (or 401)."""
    household = db.session.get(Household, household_id)
    require_group_owner(household.group if household else None)
    return household


def _check_in_active(group_id: int) -> bool:
    return db.session.scalar(select(exists().where(Event.group_id == group_id, Event.ended_at.is_(None))))


def _clean_details(payload: dict, errors: dict) -> dict:
    """Address, needs and notes: the parts both residents and captains can set."""
    address = payload.get("address")
    address = " ".join(address.split()) if isinstance(address, str) else ""
    if not address:
        errors["address"] = ["Enter your street address, like 123 Maple St, Kelowna."]
    elif len(address) > ADDRESS_MAX:
        errors["address"] = [f"Keep the address under {ADDRESS_MAX} characters."]

    notes = payload.get("notes")
    notes = notes.strip() if isinstance(notes, str) else ""
    if len(notes) > NOTES_MAX:
        errors["notes"] = [f"Keep notes under {NOTES_MAX} characters."]

    needs = {column: payload.get(key) is True for key, column in NEEDS.items()}
    return {"address": address, "notes": notes or None, **needs}


def _clean_phone(raw, field: str, errors: dict, required: bool) -> str | None:
    if not isinstance(raw, str) or not raw.strip():
        if required:
            errors[field] = ["Enter a mobile number that can get texts."]
        return None
    try:
        return normalise_phone(raw)
    except ValueError as error:
        errors[field] = [str(error)]
        return None


def _main_phone_taken(hashed: str) -> bool:
    # A number can be the main contact for only one household, so a reply maps to one check-in.
    return db.session.scalar(
        select(Contact.id).where(Contact.phone_hash == hashed, Contact.is_backup.is_(False))
    ) is not None


# ---------- Residents ----------


@bp.post("/join")
@limiter.limit("30 per hour")
def join():
    """A resident joins a group with its keyword. No account; consent to texts is required."""
    payload = request.get_json(silent=True) or {}
    errors: dict[str, list[str]] = {}

    keyword = payload.get("joinKeyword")
    keyword = keyword.strip().upper() if isinstance(keyword, str) else ""
    group = db.session.scalar(select(Group).where(Group.join_keyword == keyword)) if keyword else None
    if group is None:
        errors["joinKeyword"] = ["We couldn't find a group with that keyword. Check the spelling with your captain."]

    details = _clean_details(payload, errors)
    phone = _clean_phone(payload.get("phone"), "phone", errors, required=True)
    backup = _clean_phone(payload.get("backupPhone"), "backupPhone", errors, required=False)
    if phone and _main_phone_taken(phone_hash(phone)):
        errors["phone"] = [_PHONE_TAKEN]
    if phone and backup == phone:
        errors["backupPhone"] = ["Use a different number from your main one, or leave this blank."]
    if payload.get("consent") is not True:
        errors["consent"] = ["Tick the box to agree to check-in texts. We can't reach you without it."]
    if errors:
        return jsonify(errors=errors), 400

    household = Household(group_id=group.id, location=_point(geocode(details["address"])), **details)
    household.contacts.append(Contact(phone_encrypted=encrypt_phone(phone), phone_hash=phone_hash(phone)))
    if backup:
        household.contacts.append(
            Contact(phone_encrypted=encrypt_phone(backup), phone_hash=phone_hash(backup), is_backup=True)
        )
    db.session.add(household)
    checkins.add_household_to_active_checkin(household)  # joined mid check-in: text them too
    try:
        db.session.commit()
    except IntegrityError:  # the same number joined a moment ago
        db.session.rollback()
        return jsonify(errors={"phone": [_PHONE_TAKEN]}), 400
    # Only echo back what the resident needs to see: never phone numbers.
    return jsonify(groupName=group.name, address=household.address), 201


# ---------- Captains ----------


@bp.get("/groups/<int:group_id>/households")
@login_required
def list_households(group_id: int):
    group = require_group_access(group_id)  # sub-captains need the numbers to call; only the captain edits
    rows = db.session.execute(
        select(Household, *_lat_lng_columns()).where(Household.group_id == group.id)
    ).all()
    # Sorted in Python: Postgres' collation ignores spaces, so "123 Maple" would sort before "1 Apple".
    rows = sorted(rows, key=lambda row: row[0].address.casefold())
    return jsonify(group={"id": group.id, "name": group.name, "role": group_role(group, current_user.id)},
                   households=[_household_json(h, lat, lng) for h, lat, lng in rows])


@bp.get("/households/<int:household_id>")
@login_required
def get_household(household_id: int):
    return jsonify(household=_household_with_location(_owned_household(household_id)))


@bp.put("/households/<int:household_id>")
@login_required
def update_household(household_id: int):
    """The captain corrects the address, needs or notes. A new address is placed on the map again."""
    household = _owned_household(household_id)
    errors: dict[str, list[str]] = {}
    details = _clean_details(request.get_json(silent=True) or {}, errors)
    if errors:
        return jsonify(errors=errors), 400
    if details["address"] != household.address:
        household.location = _point(geocode(details["address"]))
    for column, value in details.items():
        setattr(household, column, value)
    db.session.commit()
    return jsonify(household=_household_with_location(household))


@bp.delete("/households/<int:household_id>")
@login_required
def delete_household(household_id: int):
    """Removes the household and its phone numbers. Blocked during a check-in."""
    household = _owned_household(household_id)
    if _check_in_active(household.group_id):
        return jsonify(error="End the check-in with All clear before removing a household."), 409
    db.session.delete(household)
    db.session.commit()
    return "", 204
