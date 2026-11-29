"""Read-only captain map APIs, using existing sessions and group ownership."""
import json
from flask import Blueprint, jsonify, request
from flask_login import current_user, login_required
from geoalchemy2 import Geometry
from sqlalchemy import cast, func, select
from app.extensions import db, limiter
from app.models import CheckIn, Contact, Flag, Household, Message
from app.security import group_role, require_group_access, require_group_owner
from app.checkins.service import active_event, main_contacts
from app.dashboard.wildfires import fetch_fires, nearby_fires
from simulation.training_replay import training_replay

bp = Blueprint('captain_map', __name__, url_prefix='/api/groups')


def _home_rows(group_id):
    point = cast(Household.location, Geometry(geometry_type='POINT', srid=4326))
    return db.session.execute(select(Household, func.ST_Y(point), func.ST_X(point)).where(Household.group_id == group_id)).all()


def _center(rows):
    coords = [(lat,lng) for _,lat,lng in rows if lat is not None and lng is not None]
    return [sum(p[i] for p in coords)/len(coords) for i in (0,1)] if coords else None


# CheckIn.reminders_sent doubles as the escalation stage (see app/jobs.py).
ESCALATION = {1: 'reminded', 2: 'captainAlerted'}
# When a household has several texts (main and backup phone, reminders), the best outcome wins.
DELIVERY_ORDER = ('sent', 'queued', 'failed', 'skipped')


def _texts(event_id):
    """Per household: how its texts went ('sent', 'queued', 'failed', 'skipped'), and when it last replied.

    A household whose numbers all replied STOP gets no text at all; snapshot() reports that as 'skipped' too.
    """
    rows = db.session.execute(
        select(Contact.household_id, Message.direction, Message.delivery_status, Message.created_at)
        .join(Contact, Message.contact_id == Contact.id)
        .where(Message.event_id == event_id)
    ).all()
    delivery, replied_at = {}, {}
    for household_id, direction, status, created_at in rows:
        if direction == 'in':
            replied_at[household_id] = max(created_at, replied_at.get(household_id, created_at))
        elif status in DELIVERY_ORDER:
            current = delivery.get(household_id)
            if current is None or DELIVERY_ORDER.index(status) < DELIVERY_ORDER.index(current):
                delivery[household_id] = status
    return delivery, replied_at


def _response(**data):
    response = jsonify(**data)
    response.headers['Cache-Control'] = 'no-store'
    return response


@bp.get('/<int:group_id>/map')
@login_required
def snapshot(group_id):
    group = require_group_access(group_id)
    rows = _home_rows(group.id)
    event = active_event(group.id)
    checks = {c.household_id: c for c in db.session.scalars(select(CheckIn).where(CheckIn.event_id == event.id))} if event else {}
    delivery, replied_at = _texts(event.id) if event else ({}, {})
    homes = []
    for h,lat,lng in rows:
        c = checks.get(h.id)
        homes.append(dict(id=h.id, address=h.address, lat=lat, lng=lng,
                          status=c.status if c else 'NOT_CHECKED_IN', checkinId=c.id if c else None,
                          reply=c.raw_text if c else None, parsedBy=c.parsed_by if c else None,
                          needs=[label for value,label in [(h.needs_mobility,'Mobility assistance'),(h.needs_no_vehicle,'No vehicle'),(h.needs_medical_equipment,'Medical equipment'),(h.has_pets,'Pets')] if value],
                          priority=h.has_priority_needs, notes=h.notes,
                          delivery=delivery.get(h.id) or ('skipped' if c and not main_contacts(h) else None), escalation=ESCALATION.get(c.reminders_sent) if c else None,
                          repliedAt=replied_at[h.id].isoformat() if h.id in replied_at else None))
    rank = {'HELP':0,'NO_REPLY':2,'UNCLEAR':3,'AWAY':4,'SAFE':5,'NOT_CHECKED_IN':6}
    homes.sort(key=lambda h: (1 if h['status']=='NO_REPLY' and h['priority'] else rank.get(h['status'],7), h['address']))
    polygon = None
    if event and event.order_polygon is not None:
        geometry = db.session.scalar(select(func.ST_AsGeoJSON(cast(event.order_polygon, Geometry(geometry_type='MULTIPOLYGON',srid=4326)))))
        polygon = json.loads(geometry) if geometry else None
    counts = {s:sum(h['status']==s for h in homes) for s in rank}
    # Things replies said about other households or needs (found by app/ai_parser.py), newest first.
    addresses = {h['id']: h['address'] for h in homes}
    flags = [dict(id=f.id, kind=f.kind, text=f.text, reportedBy=addresses.get(f.reported_by_household_id),
                  createdAt=f.created_at.isoformat())
             for f in db.session.scalars(select(Flag).where(Flag.event_id == event.id, Flag.resolved.is_(False))
                                         .order_by(Flag.id.desc()))] if event else []
    return _response(group={'id':group.id,'name':group.name,'role':group_role(group, current_user.id)}, center=_center(rows), households=homes, counts=counts,
                     event={'id':event.id,'source':event.source,'startedAt':event.started_at.isoformat()} if event else None, orderPolygon=polygon, flags=flags)


@bp.get('/<int:group_id>/map/fires')
@login_required
def fires(group_id):
    group = require_group_access(group_id)
    center = _center(_home_rows(group.id))
    if center is None:
        return _response(state='no_location', fires=[], fetchedAt=None)
    try:
        records, fetched = fetch_fires()
        return _response(state='available', fires=nearby_fires(center, records), fetchedAt=fetched)
    except (OSError, ValueError, KeyError, TypeError):
        return _response(state='unavailable', fires=[], fetchedAt=None)


@bp.post('/<int:group_id>/map/training')
@login_required
@limiter.limit("10 per minute")
def training(group_id):
    require_group_owner(group_id)  # a practice tool for the captain, not needed to run a check-in
    request.max_content_length = 4096
    try:
        result = training_replay(request.get_json(silent=True))
    except ValueError as exc:
        return _response(error=str(exc)), 400
    return _response(**result)
