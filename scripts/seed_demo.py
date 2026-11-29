"""Opt-in local demo only. Never run against the normal database."""
import os
import secrets
import sys
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sqlalchemy import select
from app import create_app
from app.extensions import db
from app.models import User, Group, Household, Event, CheckIn, Contact
from app.security import encrypt_phone, phone_hash

EMAIL = "captain@example.com"
PHONE = "+12505550101"
KEYWORD = "DEMO-OKANAGAN"


def main():
    url = urlsplit(os.environ.get("DATABASE_URL", ""))
    if (os.environ.get("ROLLCALL_LOCAL_DEMO") != "1" or
            os.environ.get("SMS_PROVIDER") != "mock" or
            url.hostname != "db" or url.path != "/rollcall_demo"):
        raise SystemExit("Refusing to seed outside the isolated mock demo database.")
    app = create_app()
    password = secrets.token_urlsafe(18)
    with app.app_context():
        user = db.session.scalar(select(User).where(User.email == EMAIL))
        if user is None:
            user = User(name="Demo Captain", email=EMAIL,
                        phone_encrypted=encrypt_phone(PHONE), phone_hash=phone_hash(PHONE))
            db.session.add(user)
        user.set_password(password)
        db.session.flush()
        group = db.session.scalar(select(Group).where(Group.join_keyword == KEYWORD))
        if group is None:
            group = Group(name="Demo — Okanagan neighbourhood", join_keyword=KEYWORD, captain_id=user.id)
            db.session.add(group)
            db.session.flush()
            event = Event(group_id=group.id, source="manual", started_by=user.id)
            db.session.add(event)
            db.session.flush()
            # Synthetic home positions and fictional replies; no real resident data.
            examples = [
                (49.849, -119.607, "HELP", "HELP", True, False),
                (49.851, -119.604, "NO_REPLY", None, False, True),
                (49.846, -119.609, "NO_REPLY", None, False, False),
                (49.848, -119.602, "SAFE", "SAFE", False, False),
                (49.844, -119.606, "AWAY", "AWAY", False, False),
                (49.852, -119.611, "UNCLEAR", "Checking now", False, False),
            ]
            for i, (lat, lng, status, reply, mobility, vehicle) in enumerate(examples, 1):
                home = Household(group_id=group.id, address=f"Demo household {i:02}",
                                 location=f"SRID=4326;POINT({lng} {lat})", needs_mobility=mobility,
                                 needs_no_vehicle=vehicle)
                db.session.add(home)
                db.session.flush()
                number = f"+125055501{10+i:02}"
                db.session.add(Contact(household_id=home.id, phone_encrypted=encrypt_phone(number),
                                       phone_hash=phone_hash(number), opted_out=True))
                db.session.add(CheckIn(event_id=event.id, household_id=home.id, status=status,
                                       raw_text=reply, parsed_by="keyword" if status in ("SAFE", "HELP", "AWAY") else None))
        elif group.captain_id != user.id:
            raise SystemExit("Demo group ownership mismatch; no changes committed.")
        db.session.commit()
        print("\nFIREWATCH LOCAL DEMO (no real SMS)")
        print(f"Captain email: {EMAIL}")
        print(f"Captain password: {password}")
        print(f"Dashboard: http://localhost:5174/groups/{group.id}/dashboard")


if __name__ == "__main__":
    main()
