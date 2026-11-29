"""The check-in flow against a real database: Start, late joiners, escalation, captain
overrides and All clear. Replies by SMS are in test_sms_webhook.py.

Database tests need TEST_DATABASE_URL (see tests/conftest.py).
"""
from datetime import timedelta
from unittest import mock

from sqlalchemy import func, select

from app.extensions import db
from app.jobs import run_escalation
from app.models import CheckIn, Event, Household, Message
from conftest import DatabaseTestCase


class CheckInFlowTests(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        self.app.config.update(SMS_PROVIDER="mock", REMINDER_AFTER_MINUTES=10, CAPTAIN_ALERT_AFTER_MINUTES=20)
        self.signup()
        self.group = self.create_group()
        self.join(phone="250-555-0201", address="101 Maple St, Kelowna")
        self.join(phone="250-555-0202", address="102 Maple St, Kelowna", needsMobility=True)

    # ---------- helpers ----------

    def join(self, **fields):
        with mock.patch("app.households.routes.geocode", return_value=None):
            response = self.join_group(**fields)
        self.assertEqual(response.status_code, 201, response.get_json())

    def start(self):
        return self.client.post(f"/api/groups/{self.group['id']}/checkin")

    def outbox(self, **filters):
        """Bodies of queued outgoing texts. captain=True: captain alerts only."""
        query = select(Message.body).where(Message.direction == "out").order_by(Message.id)
        if filters.get("captain") is True:
            query = query.where(Message.contact_id.is_(None))
        elif filters.get("captain") is False:
            query = query.where(Message.contact_id.is_not(None))
        with self.app.app_context():
            return db.session.scalars(query).all()

    def escalate_at(self, minutes):
        with self.app.app_context():
            started = db.session.scalar(select(Event.started_at))
            run_escalation(now=started + timedelta(minutes=minutes))

    def statuses(self):
        with self.app.app_context():
            rows = db.session.execute(
                select(Household.address, CheckIn.status, CheckIn.reminders_sent)
                .join(CheckIn, CheckIn.household_id == Household.id).order_by(Household.address)
            ).all()
            return [tuple(r) for r in rows]

    # ---------- Start ----------

    def test_start_creates_a_check_in_per_household_and_queues_their_texts(self):
        self.assertEqual(self.start().status_code, 201)
        self.assertEqual([s[1] for s in self.statuses()], ["NO_REPLY", "NO_REPLY"])
        texts = self.outbox(captain=False)
        self.assertEqual(len(texts), 2)
        self.assertTrue(all("wildfire check-in" in t for t in texts))

    def test_only_one_check_in_at_a_time(self):
        self.start()
        self.assertEqual(self.start().status_code, 409)

    # ---------- Late joiners ----------

    def test_household_joining_mid_check_in_is_added_and_texted(self):
        self.start()
        self.join(phone="250-555-0203", address="103 Maple St, Kelowna")
        self.assertIn(("103 Maple St, Kelowna", "NO_REPLY", 0), self.statuses())
        self.assertEqual(len(self.outbox(captain=False)), 3)

    def test_household_joining_with_no_check_in_running_gets_nothing(self):
        self.join(phone="250-555-0203", address="103 Maple St, Kelowna")
        with self.app.app_context():
            self.assertEqual(db.session.scalar(select(func.count(CheckIn.id))), 0)
        self.assertEqual(self.outbox(), [])

    # ---------- Escalation ----------

    def test_nothing_happens_before_ten_minutes(self):
        self.start()
        self.escalate_at(9)
        self.assertEqual(len(self.outbox()), 2)  # just the two check-in texts

    def test_reminder_at_ten_minutes_only_once(self):
        self.start()
        self.escalate_at(10)
        self.escalate_at(15)
        reminders = [t for t in self.outbox(captain=False) if "haven't heard from you" in t]
        self.assertEqual(len(reminders), 2)  # one per household, not repeated at 15
        self.assertEqual({s[2] for s in self.statuses()}, {1})
        self.assertEqual(self.outbox(captain=True), [])

    def test_one_captain_alert_at_twenty_minutes_counting_no_replies(self):
        self.start()
        self.escalate_at(10)
        self.escalate_at(20)
        self.escalate_at(30)
        alerts = self.outbox(captain=True)
        self.assertEqual(len(alerts), 1)
        self.assertIn("2 households haven't replied after 20 min", alerts[0])

    def test_households_that_replied_never_escalate(self):
        self.start()
        with self.app.app_context():
            first = db.session.scalar(select(CheckIn).order_by(CheckIn.id))
            first_id = first.id
        response = self.client.post(f"/api/checkins/{first_id}/status", json={"status": "SAFE"})
        self.assertEqual(response.status_code, 200, response.get_json())
        self.escalate_at(25)
        self.assertEqual(sum("haven't heard from you" in t for t in self.outbox(captain=False)), 1)
        self.assertIn("1 household hasn't replied", self.outbox(captain=True)[0])

    # ---------- Captain overrides and All clear ----------

    def test_captain_can_mark_a_household(self):
        self.start()
        with self.app.app_context():
            checkin_id = db.session.scalar(select(CheckIn.id).order_by(CheckIn.id))
        response = self.client.post(f"/api/checkins/{checkin_id}/status", json={"status": "away"})
        self.assertEqual(response.get_json()["checkin"], {"id": checkin_id, "status": "AWAY", "parsedBy": "captain"})
        bad = self.client.post(f"/api/checkins/{checkin_id}/status", json={"status": "maybe"})
        self.assertEqual(bad.status_code, 400)

    def test_all_clear_ends_the_check_in_texts_everyone_and_sets_deletion_time(self):
        event = self.start().get_json()["event"]
        response = self.client.post(f"/api/events/{event['id']}/all-clear")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.get_json()["event"]["active"])
        with self.app.app_context():
            ended = db.session.get(Event, event["id"])
            self.assertEqual(ended.purge_after - ended.ended_at, timedelta(hours=self.app.config["RETENTION_HOURS"]))
        self.assertEqual(sum("closed this check-in" in t for t in self.outbox(captain=False)), 2)
        with self.app.app_context():
            checkin_id = db.session.scalar(select(CheckIn.id))
        late = self.client.post(f"/api/checkins/{checkin_id}/status", json={"status": "SAFE"})
        self.assertEqual(late.status_code, 409)
        self.assertEqual(self.start().status_code, 201)  # a new check-in can start afterwards
