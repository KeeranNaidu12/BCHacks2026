"""Drive the SMS loop from the command line, before signup and join pages exist.

    python scripts/sms_demo.py setup --phone +12505550100 --phone +12505550101
    python scripts/sms_demo.py start
    python scripts/sms_demo.py reply --phone +12505550100 --body "safe"   # fake a reply (mock only)
    python scripts/sms_demo.py status
    python scripts/sms_demo.py clear

The worker sends the queued texts: `docker compose up` starts it, or run `python -m app.worker`.
With SMS_PROVIDER=twilio the phones get real texts and real replies come in through ngrok.
"""
import argparse
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select  # noqa: E402

from app import create_app  # noqa: E402
from app.checkins import service  # noqa: E402
from app.extensions import db  # noqa: E402
from app.models import CheckIn, Contact, Group, Household, Message, User  # noqa: E402
from geoalchemy2.elements import WKTElement  # noqa: E402

from app.security import encrypt_phone, normalise_phone, phone_hash  # noqa: E402

KEYWORD = "DEMO"
EMAIL = "demo-captain@firewatch.test"
# Fictional 555-01xx numbers. Pass real ones with --captain-phone / --phone for Twilio.
DEFAULT_CAPTAIN_PHONE = "+12505550199"
# Around Upper Mission, Kelowna, so the dashboard map has something to show.
BASE_LAT, BASE_LNG = 49.8340, -119.4590


def demo_group() -> Group:
    group = db.session.scalar(select(Group).where(Group.join_keyword == KEYWORD))
    if group is None:
        sys.exit("No demo group. Run: python scripts/sms_demo.py setup --phone ...")
    return group


def setup(args) -> None:
    old = db.session.scalar(select(Group).where(Group.join_keyword == KEYWORD))
    if old:
        db.session.delete(old)
        db.session.flush()
    captain = db.session.scalar(select(User).where(User.email == EMAIL))
    captain_phone = normalise_phone(args.captain_phone)
    if captain is None:
        captain = User(email=EMAIL, name="Demo Captain")
        captain.set_password("demo-pass-123")
        db.session.add(captain)
    captain.phone_encrypted = encrypt_phone(captain_phone)
    captain.phone_hash = phone_hash(captain_phone)
    group = Group(name="Demo Street", join_keyword=KEYWORD, captain=captain)
    db.session.add(group)
    for i, raw in enumerate(args.phone, start=1):
        phone = normalise_phone(raw)
        lat, lng = BASE_LAT + 0.0012 * (i % 3), BASE_LNG + 0.0018 * (i // 3)
        household = Household(group=group, address=f"{100 + i} Demo Street, Kelowna",
                              location=WKTElement(f"POINT({lng} {lat})", srid=4326),
                              needs_mobility=(i == 2))
        household.contacts.append(Contact(phone_encrypted=encrypt_phone(phone),
                                          phone_hash=phone_hash(phone)))
        db.session.add(household)
    db.session.commit()
    print(f"Group '{group.name}' (id {group.id}) with {len(args.phone)} household(s). "
          f"Captain login: {EMAIL} / demo-pass-123")


def start(_args) -> None:
    group = demo_group()
    event = service.start_checkin(group, group.captain_id)
    print(f"Event {event.id} started. The worker will send the texts.")


def reply(args) -> None:
    app = create_app({"SMS_PROVIDER": "mock", "RATELIMIT_STORAGE_URI": "memory://"})
    resp = app.test_client().post("/sms/inbound", data={
        "From": normalise_phone(args.phone), "Body": args.body,
        "MessageSid": "SMdemo" + uuid.uuid4().hex[:26],
    })
    print(resp.status_code, resp.get_data(as_text=True))


def status(_args) -> None:
    group = demo_group()
    event = service.active_event(group.id)
    if event is None:
        print("No active check-in.")
        return
    print(f"Event {event.id}, started {event.started_at:%H:%M:%S}")
    for c in db.session.scalars(select(CheckIn).where(CheckIn.event_id == event.id)):
        print(f"  {c.household.address:<32} {c.status:<9} by={c.parsed_by or '-':<8} "
              f"stage={c.reminders_sent} text={c.raw_text!r}")
    for m in db.session.scalars(select(Message).where(Message.event_id == event.id).order_by(Message.id)):
        who = "captain" if m.contact_id is None else f"contact {m.contact_id}"
        print(f"  [{m.direction} {m.delivery_status:<8}] {who:<11} {m.body}")


def clear(_args) -> None:
    event = service.active_event(demo_group().id)
    if event:
        service.all_clear(event)
        print("All clear queued.")


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("setup")
    p.add_argument("--phone", action="append", required=True)
    p.add_argument("--captain-phone", default=DEFAULT_CAPTAIN_PHONE,
                   help="where captain alerts go (use your own phone with Twilio)")
    sub.add_parser("start")
    p = sub.add_parser("reply")
    p.add_argument("--phone", required=True)
    p.add_argument("--body", required=True)
    sub.add_parser("status")
    sub.add_parser("clear")
    args = parser.parse_args()

    with create_app().app_context():
        {"setup": setup, "start": start, "reply": reply, "status": status, "clear": clear}[args.cmd](args)


if __name__ == "__main__":
    main()
