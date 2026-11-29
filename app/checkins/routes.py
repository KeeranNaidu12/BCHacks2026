"""Captain check-in actions as a JSON API for the React dashboard.

Requests that change data need the X-CSRFToken header (see frontend/src/api.ts).
Every route checks that the logged-in user is this group's captain.
"""
from flask import Blueprint, abort, jsonify, request
from flask_login import current_user, login_required
from geoalchemy2 import Geometry
from sqlalchemy import cast, func, select

from app.checkins import service
from app.extensions import db
from app.models import CheckIn, Event, Group, Household

bp = Blueprint("checkins", __name__, url_prefix="/api")

# Lower sorts first on the captain's priority list.
_PRIORITY = {"HELP": 0, "NO_REPLY": 2, "UNCLEAR": 3, "AWAY": 4, "SAFE": 5}


def _require_captain(group: Group) -> None:
    # TODO: swap for A's require_group_captain() when captains move to their own table.
    if group.captain_id != current_user.id:
        abort(404)  # 404, not 403: don't confirm the group exists


def _event_json(event: Event) -> dict:
    return {
        "id": event.id,
        "groupId": event.group_id,
        "startedAt": event.started_at.isoformat() if event.started_at else None,
        "endedAt": event.ended_at.isoformat() if event.ended_at else None,
        "active": event.is_active,
    }


def _rank(status: str, has_priority_needs: bool) -> int:
    if status == "NO_REPLY" and has_priority_needs:
        return 1
    return _PRIORITY.get(status, 9)


@bp.get("/groups/<int:group_id>/checkin")
@login_required
def current(group_id: int):
    """The active check-in for the dashboard: summary, map points and priority list."""
    group = db.get_or_404(Group, group_id)
    _require_captain(group)
    event = service.active_event(group.id)
    if event is None:
        return jsonify(event=None)

    point = cast(Household.location, Geometry(geometry_type="POINT", srid=4326))
    rows = db.session.execute(
        select(CheckIn, Household, func.ST_Y(point), func.ST_X(point))
        .join(Household, CheckIn.household_id == Household.id)
        .where(CheckIn.event_id == event.id)
    ).all()

    checkins = []
    counts = {status: 0 for status in _PRIORITY}
    for checkin, household, lat, lng in rows:
        counts[checkin.status] = counts.get(checkin.status, 0) + 1
        checkins.append({
            "id": checkin.id,
            "status": checkin.status,
            "parsedBy": checkin.parsed_by,
            "reply": checkin.raw_text,
            "remindersSent": checkin.reminders_sent,
            "updatedAt": checkin.updated_at.isoformat() if checkin.updated_at else None,
            "household": {
                "id": household.id,
                "address": household.address,
                "lat": lat,
                "lng": lng,
                "needsMobility": household.needs_mobility,
                "needsNoVehicle": household.needs_no_vehicle,
                "needsMedicalEquipment": household.needs_medical_equipment,
                "hasPets": household.has_pets,
                "hasPriorityNeeds": household.has_priority_needs,
            },
        })
    checkins.sort(key=lambda c: (_rank(c["status"], c["household"]["hasPriorityNeeds"]),
                                 c["household"]["address"]))
    return jsonify(event=_event_json(event), counts=counts, checkins=checkins)


@bp.post("/groups/<int:group_id>/checkin")
@login_required
def start(group_id: int):
    group = db.get_or_404(Group, group_id)
    _require_captain(group)
    try:
        event = service.start_checkin(group, current_user.id)
    except service.CheckInError as exc:
        return jsonify(error=str(exc)), 409
    return jsonify(event=_event_json(event)), 201


@bp.post("/events/<int:event_id>/all-clear")
@login_required
def all_clear(event_id: int):
    event = db.get_or_404(Event, event_id)
    _require_captain(event.group)
    service.all_clear(event)
    return jsonify(event=_event_json(event))


@bp.post("/checkins/<int:checkin_id>/status")
@login_required
def mark(checkin_id: int):
    checkin = db.get_or_404(CheckIn, checkin_id)
    _require_captain(checkin.event.group)
    status = ((request.get_json(silent=True) or {}).get("status") or "").upper()
    try:
        service.captain_mark(checkin, status)
    except service.CheckInError as exc:
        code = 409 if "ended" in str(exc) else 400
        return jsonify(error=str(exc)), code
    return jsonify(checkin={"id": checkin.id, "status": checkin.status,
                            "parsedBy": checkin.parsed_by})
