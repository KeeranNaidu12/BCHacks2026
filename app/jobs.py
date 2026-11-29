"""Background work run by app/worker.py: send queued texts, and escalate no-replies.

Escalation is computed from the database on every tick rather than with delayed
jobs, so a worker restart can't lose a reminder, and it runs the same on Windows.
"""
import logging
from datetime import datetime, timezone

from flask import current_app
from sqlalchemy import select

from app.checkins.service import get_alert_recipients, main_contacts, queue_text
from app.extensions import db
from app.models import CheckIn, Event, Message
from app.security import decrypt_phone
from app.sms import SMSError, copy, get_provider

log = logging.getLogger(__name__)

WAITING = ("NO_REPLY", "UNCLEAR")


# ---------- Sending ----------


def send_next() -> str | None:
    """Send the oldest queued text. Returns its new status ('sent', 'failed' or 'skipped'),
    or None when the queue is empty.

    FOR UPDATE SKIP LOCKED lets several workers share the queue without double-sending.
    """
    msg = db.session.scalar(
        select(Message)
        .where(Message.direction == "out", Message.delivery_status == "queued")
        .order_by(Message.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if msg is None:
        db.session.rollback()
        return None

    if msg.contact is not None:
        recipients = [] if msg.contact.opted_out else [decrypt_phone(msg.contact.phone_encrypted)]
    else:
        recipients = get_alert_recipients(msg.event)

    if not recipients:
        msg.delivery_status = "skipped"
    else:
        provider = get_provider()
        try:
            sids = [provider.send(to, msg.body) for to in recipients]
            msg.twilio_sid = sids[0]
            msg.delivery_status = "sent"
        except SMSError as exc:
            log.warning("Send failed for message %s: %s", msg.id, exc)
            msg.delivery_status = "failed"
    db.session.commit()
    return msg.delivery_status


def send_pending(limit: int = 50) -> dict[str, int]:
    """Work through the queue. Returns how many texts ended up sent, failed or skipped."""
    counts = {"sent": 0, "failed": 0, "skipped": 0}
    for _ in range(limit):
        status = send_next()
        if status is None:
            break
        counts[status] = counts.get(status, 0) + 1
    return counts


# ---------- Escalation ----------


def escalation_steps(minutes: float, status: str, reminders_sent: int,
                     remind_after: int, alert_after: int) -> list[str]:
    """What's due for one check-in. Pure, so it's unit-tested without a database.

    reminders_sent doubles as the escalation stage: 0 = nothing sent,
    1 = household reminded, 2 = captain alerted.
    """
    if status not in WAITING:
        return []
    steps = []
    if reminders_sent < 1 and status == "NO_REPLY" and minutes >= remind_after:
        steps.append("remind")
    if reminders_sent < 2 and minutes >= alert_after:
        steps.append("alert")
    return steps


def run_escalation(now: datetime | None = None) -> None:
    now = now or datetime.now(timezone.utc)
    cfg = current_app.config
    remind_after, alert_after = cfg["REMINDER_AFTER_MINUTES"], cfg["CAPTAIN_ALERT_AFTER_MINUTES"]

    events = db.session.scalars(
        select(Event).where(Event.ended_at.is_(None)).with_for_update(skip_locked=True)
    ).all()
    for event in events:
        minutes = (now - event.started_at).total_seconds() / 60
        if minutes < remind_after:
            continue
        newly_alerted = 0
        checkins = db.session.scalars(
            select(CheckIn).where(CheckIn.event_id == event.id, CheckIn.status.in_(WAITING))
        ).all()
        for checkin in checkins:
            steps = escalation_steps(minutes, checkin.status, checkin.reminders_sent,
                                     remind_after, alert_after)
            if "remind" in steps:
                for contact in main_contacts(checkin.household):
                    queue_text(event, contact, copy.reminder(event.group.name))
                checkin.reminders_sent = 1
            if "alert" in steps:
                checkin.reminders_sent = 2
                newly_alerted += 1
        if newly_alerted:
            queue_text(event, None, copy.captain_no_reply(event.group.name, newly_alerted, alert_after))
    db.session.commit()
