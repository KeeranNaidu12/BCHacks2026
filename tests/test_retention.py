"""Emergency data is deleted after All clear + RETENTION_HOURS. Setup data is kept.

Uses the real check-in service (start, All clear) so the purge time is set the way it is in the app.
Database tests need TEST_DATABASE_URL (see tests/conftest.py).
"""
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from app.checkins import service
from app.extensions import db
from app.models import CheckIn, Contact, Event, Flag, Group, Household, Message, User
from app.retention import purge_expired
from conftest import DatabaseTestCase


class RetentionTests(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        self.signup()
        self.group_id = self.create_group()["id"]
        self.add_household(self.group_id, phone="250-555-0201")
        self.add_household(self.group_id, phone="250-555-0202", address="5 Oak St")
        self.ctx = self.app.app_context()
        self.ctx.push()

    def tearDown(self):
        db.session.remove()
        self.ctx.pop()
        super().tearDown()

    def run_check_in(self, all_clear=True) -> Event:
        """Start a check-in with a reply and a flag, then (optionally) send All clear."""
        group = db.session.get(Group, self.group_id)
        event = service.start_checkin(group, db.session.scalar(select(User.id)))
        household = group.households[0]
        db.session.add_all([
            Message(event_id=event.id, direction="in", body="help my mum can't walk"),
            Flag(event_id=event.id, household_id=household.id, kind="mobility_need", text="mum can't walk"),
        ])
        db.session.commit()
        if all_clear:
            service.all_clear(event)
        return event

    def count(self, model) -> int:
        return db.session.scalar(select(func.count()).select_from(model))

    def test_all_clear_sets_purge_time_from_retention_hours(self):
        event = self.run_check_in()
        self.assertEqual(event.purge_after - event.ended_at, timedelta(hours=self.app.config["RETENTION_HOURS"]))

    def test_kept_until_the_purge_time(self):
        event = self.run_check_in()
        self.assertEqual(purge_expired(now=event.purge_after - timedelta(minutes=1)), 0)
        self.assertEqual(self.count(Event), 1)
        self.assertEqual(self.count(CheckIn), 2)

    def test_after_purge_time_all_emergency_data_is_deleted(self):
        event = self.run_check_in()
        self.assertGreater(self.count(Message), 0)
        self.assertEqual(purge_expired(now=event.purge_after + timedelta(seconds=1)), 1)
        for model in (Event, CheckIn, Message, Flag):
            with self.subTest(table=model.__tablename__):
                self.assertEqual(self.count(model), 0)

    def test_setup_data_is_kept(self):
        event = self.run_check_in()
        purge_expired(now=event.purge_after + timedelta(seconds=1))
        self.assertEqual(self.count(Group), 1)
        self.assertEqual(self.count(Household), 2)
        self.assertEqual(self.count(Contact), 2)
        self.assertEqual(self.count(User), 1)

    def test_a_running_check_in_is_never_deleted(self):
        event = self.run_check_in(all_clear=False)
        # Even with a purge time set by mistake, a check-in that hasn't ended stays.
        event.purge_after = datetime.now(timezone.utc) - timedelta(days=1)
        db.session.commit()
        self.assertEqual(purge_expired(), 0)
        self.assertEqual(self.count(CheckIn), 2)

    def test_only_expired_events_are_deleted(self):
        old = self.run_check_in()
        old.purge_after = datetime.now(timezone.utc) - timedelta(hours=1)
        db.session.commit()
        recent = self.run_check_in()  # All clear just now: 72 hours to go
        self.assertEqual(purge_expired(), 1)
        self.assertEqual(db.session.scalars(select(Event.id)).all(), [recent.id])
        self.assertEqual(self.count(CheckIn), 2)  # only the recent event's check-ins remain

    def test_group_can_start_a_new_check_in_after_purge(self):
        event = self.run_check_in()
        purge_expired(now=event.purge_after + timedelta(seconds=1))
        self.run_check_in(all_clear=False)
        self.assertEqual(self.count(CheckIn), 2)
