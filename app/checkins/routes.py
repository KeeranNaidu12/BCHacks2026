"""Captain check-in actions as a JSON API for the React dashboard.
The dashboard reads check-in data from GET /api/groups/<id>/map (app/dashboard/routes.py).

Requests that change data need the X-CSRFToken header (see frontend/src/api.ts).
Every route checks that the logged-in user is this group's captain or one of its sub-captains.
"""
from flask import Blueprint, jsonify, request
from flask_login import current_user, login_required

from app.checkins import service
from app.extensions import db
from app.models import CheckIn, Event, Flag
from app.security import require_group_access

bp = Blueprint("checkins", __name__, url_prefix="/api")


def _event_json(event: Event) -> dict:
    return {
        "id": event.id,
        "groupId": event.group_id,
        "startedAt": event.started_at.isoformat() if event.started_at else None,
        "endedAt": event.ended_at.isoformat() if event.ended_at else None,
        "active": event.is_active,
    }


@bp.post("/groups/<int:group_id>/checkin")
@login_required
def start(group_id: int):
    group = require_group_access(group_id)
    try:
        event = service.start_checkin(group, current_user.id)
    except service.CheckInError as exc:
        return jsonify(error=str(exc)), 409
    return jsonify(event=_event_json(event)), 201


@bp.post("/events/<int:event_id>/all-clear")
@login_required
def all_clear(event_id: int):
    event = db.get_or_404(Event, event_id)
    require_group_access(event.group)
    service.all_clear(event)
    return jsonify(event=_event_json(event))


@bp.post("/checkins/<int:checkin_id>/status")
@login_required
def mark(checkin_id: int):
    checkin = db.get_or_404(CheckIn, checkin_id)
    require_group_access(checkin.event.group)
    status = ((request.get_json(silent=True) or {}).get("status") or "").upper()
    try:
        service.captain_mark(checkin, status)
    except service.CheckInError as exc:
        code = 409 if "ended" in str(exc) else 400
        return jsonify(error=str(exc)), code
    return jsonify(checkin={"id": checkin.id, "status": checkin.status,
                            "parsedBy": checkin.parsed_by})


@bp.post("/flags/<int:flag_id>/resolve")
@login_required
def resolve_flag(flag_id: int):
    """The captain has dealt with a resident report, so it leaves the dashboard."""
    flag = db.session.get(Flag, flag_id)
    require_group_access(flag.event.group_id if flag else None)  # 404 if missing or not their group
    flag.resolved = True
    db.session.commit()
    return "", 204
