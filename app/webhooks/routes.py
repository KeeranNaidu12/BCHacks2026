"""Twilio's inbound SMS webhook. Point the number's "A message comes in" at POST /sms/inbound."""
import logging

from flask import Blueprint, Response, abort, request
from sqlalchemy import null, select
from sqlalchemy.exc import IntegrityError
from twilio.twiml.messaging_response import MessagingResponse

from app.checkins import service
from app.extensions import csrf, db, limiter
from app.models import Contact, Message
from app.parser import ParseResult, parse_reply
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
    # Twilio's HELP keywords (Advanced Opt-Out). Twilio has already texted its HELP reply,
    # so we must not send a second one, and the household is asking for help whatever the
    # exact word was (a custom keyword like "info" wouldn't parse as HELP).
    twilio_help = opt_out_type == "HELP"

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
        return _twiml(None if twilio_help else copy.no_active_checkin())

    db.session.add(
        Message(event=event, contact=contact, direction="in", body=body,
                twilio_sid=sid, delivery_status="received")
    )

    # 4. Parse with keywords and update the check-in. The worker's AI parser reads it next.
    result = ParseResult("HELP", True) if twilio_help else parse_reply(body)
    checkin = service.get_checkin(event, household.id)
    checkin.ai_flags = null()  # a new reply: let the AI parser read it (SQL NULL, not JSON null)
    if result.status == "UNCLEAR":
        checkin.raw_text = body
        if checkin.status == "NO_REPLY":
            checkin.status = "UNCLEAR"  # they replied, but we don't know what it means
        reply = copy.unclear()
    else:
        service.set_status(checkin, result.status, parsed_by="keyword", raw_text=body)
        reply = copy.ack(result.status)

    try:
        db.session.commit()
    except IntegrityError:  # a retry of the same MessageSid won the race
        db.session.rollback()
        return _twiml()

    return _twiml(None if twilio_help else reply)
