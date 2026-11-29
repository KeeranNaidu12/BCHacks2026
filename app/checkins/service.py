"""Check-in logic: start, record replies, captain overrides, All clear.

Sending is never done here. Texts are written to the messages table as 'queued'
(an outbox) in the same transaction as the event, and app/worker.py sends them.
So a crash can't leave an event with texts that were never queued.
"""
from datetime import datetime, timedelta, timezone

from flask import current_app
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import CheckIn, Contact, Event, Group, Household, Message
from app.security import decrypt_phone
from app.sms import copy

CAPTAIN_STATUSES = ("SAFE", "HELP", "AWAY")


class CheckInError(Exception):
    pass


def active_event(group_id: int) -> Event | None:
    return db.session.scalar(
        select(Event).where(Event.group_id == group_id, Event.ended_at.is_(None))
    )


def main_contacts(household: Household) -> list[Contact]:
    """Who gets texted. Backup contacts are a stretch goal."""
    return [c for c in household.contacts if not c.is_backup and not c.opted_out]


def queue_text(event: Event, contact: Contact | None, body: str) -> Message:
    """contact=None means the text goes to the captain (see get_alert_recipients)."""
    msg = Message(
        event=event, contact=contact, direction="out", body=body, delivery_status="queued"
    )
    db.session.add(msg)
    return msg


def start_checkin(group: Group, started_by_id: int) -> Event:
    if active_event(group.id):
        raise CheckInError("A check-in is already running for this group.")

    event = Event(group=group, source="manual", started_by=started_by_id)
    db.session.add(event)
    body = copy.checkin(group.name)
    for household in group.households:
        db.session.add(CheckIn(event=event, household=household, status="NO_REPLY"))
        for contact in main_contacts(household):
            queue_text(event, contact, body)
    try:
        db.session.commit()
    except IntegrityError as exc:  # two captains pressed Start at once
        db.session.rollback()
        raise CheckInError("A check-in is already running for this group.") from exc
    return event


def add_household_to_active_checkin(household: Household) -> Event | None:
    """Bring a household that joins mid check-in into it: a NO_REPLY check-in row plus the
    check-in text, exactly as if they had been there when the captain pressed Start.

    Call before committing the new household. Does nothing if no check-in is running.
    Returns the event it was added to, or None.
    """
    event = active_event(household.group_id)
    if event is None:
        return None
    db.session.add(CheckIn(event=event, household=household, status="NO_REPLY"))
    body = copy.checkin(event.group.name)
    for contact in main_contacts(household):
        queue_text(event, contact, body)
    return event


def get_checkin(event: Event, household_id: int) -> CheckIn:
    """The household's check-in row, created if they joined after Start."""
    checkin = db.session.scalar(
        select(CheckIn).where(CheckIn.event_id == event.id, CheckIn.household_id == household_id)
    )
    if checkin is None:
        checkin = CheckIn(event=event, household_id=household_id, status="NO_REPLY")
        db.session.add(checkin)
    return checkin


def set_status(checkin: CheckIn, status: str, parsed_by: str, raw_text: str | None = None) -> None:
    """Latest reply wins. HELP also queues a text to the captain."""
    was_help = checkin.status == "HELP"
    checkin.status = status
    checkin.parsed_by = parsed_by
    if raw_text is not None:
        checkin.raw_text = raw_text
    if status == "HELP" and not was_help and parsed_by != "captain":
        event = checkin.event
        queue_text(event, None, copy.captain_help(event.group.name, checkin.household.address))


def captain_mark(checkin: CheckIn, status: str) -> None:
    if status not in CAPTAIN_STATUSES:
        raise CheckInError(f"Unknown status {status!r}")
    if not checkin.event.is_active:
        raise CheckInError("This check-in has ended.")
    set_status(checkin, status, parsed_by="captain")
    db.session.commit()


def all_clear(event: Event) -> None:
    if not event.is_active:
        return
    now = datetime.now(timezone.utc)
    event.ended_at = now
    event.purge_after = now + timedelta(hours=current_app.config["RETENTION_HOURS"])
    body = copy.all_clear(event.group.name)
    for household in event.group.households:
        for contact in main_contacts(household):
            queue_text(event, contact, body)
    db.session.commit()


def get_alert_recipients(event: Event) -> list[str]:
    """Phone numbers for captain alerts: the captain first, then every sub-captain.

    The one place that decides who gets captain alerts. Everyone gets them at once, so a HELP
    still reaches someone if the captain is asleep, out of signal or evacuating themselves.
    Captains give a phone at signup; CAPTAIN_ALERT_NUMBER is only a fallback for demo data.
    """
    people = [event.group.captain] + [sub.user for sub in event.group.sub_captains]
    numbers = []
    for person in people:
        encrypted = getattr(person, "phone_encrypted", None)
        number = decrypt_phone(encrypted) if encrypted else None
        if number and number not in numbers:
            numbers.append(number)
    if numbers:
        return numbers
    fallback = current_app.config.get("CAPTAIN_ALERT_NUMBER")
    return [fallback] if fallback else []
