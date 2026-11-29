"""Twilio's inbound SMS webhook. Point the number's "A message comes in" at POST /sms/inbound."""
import logging

from flask import Blueprint, Response, abort, request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from twilio.twiml.messaging_response import MessagingResponse

from app.ai_parser import combine, read_reply
from app.checkins import service
from app.extensions import csrf, db, limiter
from app.models import Contact, Flag, Message
from app.parser import parse_reply
from app.security import normalise_phone, phone_hash
from app.sms import copy, get_provider

log = logging.getLogger(__name__)
bp = Blueprint("webhooks", __name__, url_prefix="/sms")
csrf.exempt(bp)  # Twilio can't send a CSRF token; the signature check replaces it


def _twiml(reply: str | None = None) -> Response:
    resp = MessagingResponse()
    if reply:
        resp.message(reply)
    return Response(str(resp), mimetype="application/xml")


def _find_contact(hashed: str) -> Contact | None:
    """Main contact first (unique per number), then any backup."""
    contacts = db.session.scalars(
        select(Contact).where(Contact.phone_hash == hashed).order_by(Contact.is_backup)
    ).all()
    return contacts[0] if contacts else None


@bp.post("/inbound")
@limiter.limit("20/minute", key_func=lambda: request.form.get("From", "unknown"))
def inbound():
    # 1. Reject anything Twilio didn't sign, so nobody can fake "I'm safe".
    # Behind ngrok this needs TRUST_PROXY=true, or request.url is http:// and never matches.
    signature = request.headers.get("X-Twilio-Signature", "")
    if not get_provider().validate_request(request.url, request.form.to_dict(), signature):
        log.warning("Rejected inbound SMS with a bad signature")
        abort(403)

    sid = request.form.get("MessageSid") or None
    body = (request.form.get("Body") or "")[:1600]
    opt_out_type = (request.form.get("OptOutType") or "").upper()

    # 2. Twilio retries on timeouts; don't record the same reply twice.
    if sid and db.session.scalar(select(Message.id).where(Message.twilio_sid == sid)):
        return _twiml()

    try:
        contact = _find_contact(phone_hash(normalise_phone(request.form.get("From", ""))))
    except ValueError:  # not a phone number we could have stored
        contact = None
    if contact is None:
        return _twiml()  # unknown number: stay silent, don't confirm anything

    # 3. STOP/START. Twilio already replied and blocks sends itself; just mirror it.
    if opt_out_type in ("STOP", "START"):
        contact.opted_out = opt_out_type == "STOP"
        db.session.commit()
        return _twiml()

    household = contact.household
    event = service.active_event(household.group_id)
    if event is None:
        return _twiml(copy.no_active_checkin())

    db.session.add(
        Message(event=event, contact=contact, direction="in", body=body,
                twilio_sid=sid, delivery_status="received")
    )

    # 4. Parse and update the check-in. Keywords first; if they weren't sure, the AI reads it too.
    #    The AI can settle UNCLEAR or raise to HELP, never lower HELP (see combine in app/ai_parser.py).
    result = parse_reply(body)
    reading = read_reply(body) if not result.confident else None
    status, parsed_by = combine(result.status, reading)
    checkin = service.get_checkin(event, household.id)
    if reading is not None:
        checkin.ai_flags = reading.as_json()
        for flag in reading.flags:
            db.session.add(Flag(event=event, reported_by_household_id=household.id, kind=flag.kind, text=flag.text))
    if status == "UNCLEAR":
        checkin.raw_text = body
        if checkin.status == "NO_REPLY":
            checkin.status = "UNCLEAR"  # they replied, but we don't know what it means
        reply = copy.unclear()
    else:
        service.set_status(checkin, status, parsed_by=parsed_by, raw_text=body)
        reply = copy.ack(status)

    try:
        db.session.commit()
    except IntegrityError:  # a retry of the same MessageSid won the race
        db.session.rollback()
        return _twiml()

    # A bare HELP also triggers Twilio's own canned HELP reply (see docs/sms-setup.md).
    return _twiml(reply)
