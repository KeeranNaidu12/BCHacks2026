"""Captain actions. Forms from C's templates POST here and must include csrf_token()."""
from flask import Blueprint, abort, flash, redirect, request, url_for
from flask_login import current_user, login_required

from app.checkins import service
from app.extensions import db
from app.models import CheckIn, Event, Group

bp = Blueprint("checkins", __name__)


def _require_captain(group: Group) -> None:
    # TODO: swap for A's require_group_owner()/require_group_captain() once it's on main.
    if group.captain_id != current_user.id:
        abort(404)  # 404, not 403: don't confirm the group exists


def _back():
    # TODO: point at C's real dashboard route once it exists.
    return redirect(url_for("dashboard.home"))


@bp.post("/groups/<int:group_id>/checkin")
@login_required
def start(group_id: int):
    group = db.get_or_404(Group, group_id)
    _require_captain(group)
    try:
        service.start_checkin(group, current_user.id)
        flash("Check-in started. Texts are going out now.")
    except service.CheckInError as exc:
        flash(str(exc))
    return _back()


@bp.post("/events/<int:event_id>/all-clear")
@login_required
def all_clear(event_id: int):
    event = db.get_or_404(Event, event_id)
    _require_captain(event.group)
    service.all_clear(event)
    flash("All clear sent. Check-in closed.")
    return _back()


@bp.post("/checkins/<int:checkin_id>/status")
@login_required
def mark(checkin_id: int):
    checkin = db.get_or_404(CheckIn, checkin_id)
    _require_captain(checkin.event.group)
    try:
        service.captain_mark(checkin, request.form.get("status", ""))
    except service.CheckInError as exc:
        flash(str(exc))
    return _back()
