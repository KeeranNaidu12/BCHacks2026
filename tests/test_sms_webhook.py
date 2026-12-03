"""Residents' replies through POST /sms/inbound, against a real database.

Uses the mock SMS provider, which accepts any request (the signature check itself is in
test_signature.py). Database tests need TEST_DATABASE_URL (see tests/conftest.py).
"""
import uuid
from unittest import mock

from sqlalchemy import select

from app.extensions import db
from app.models import CheckIn, Contact, Message
from conftest import DatabaseTestCase
from app.sms import copy

RESIDENT = "+12505550200"  # join_group()'s default phone


class InboundSmsTests(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        # Replies must go through the mock provider even if .env says twilio.
        self.app.config["SMS_PROVIDER"] = "mock"
        self.signup()
        self.group = self.create_group()
        with mock.patch("app.households.routes.geocode", return_value=None):
            self.assertEqual(self.join_group().status_code, 201)
        response = self.client.post(f"/api/groups/{self.group['id']}/checkin")
        self.assertEqual(response.status_code, 201, response.get_json())

    def reply(self, body, **extra):
        data = {"From": RESIDENT, "Body": body, "MessageSid": "SM" + uuid.uuid4().hex, **extra}
        return self.client.post("/sms/inbound", data=data)

    def checkin(self):
        with self.app.app_context():
            return db.session.scalar(select(CheckIn))

    def captain_alerts(self):
        with self.app.app_context():
            return db.session.scalars(
                select(Message).where(Message.direction == "out", Message.contact_id.is_(None))
            ).all()

    def test_safe_reply_marks_safe_and_answers(self):
        response = self.reply("we're safe")
        self.assertEqual(response.status_code, 200)
        self.assertIn("marked SAFE", response.get_data(as_text=True))
        checkin = self.checkin()
        self.assertEqual((checkin.status, checkin.parsed_by, checkin.raw_text), ("SAFE", "keyword", "we're safe"))
        self.assertEqual(self.captain_alerts(), [])

    def test_help_text_marks_help_alerts_captain_and_answers(self):
        response = self.reply("need help, car won't start")
        self.assertIn("captain has been alerted", response.get_data(as_text=True))
        self.assertEqual(self.checkin().status, "HELP")
        self.assertEqual(len(self.captain_alerts()), 1)

    def test_twilio_help_keyword_alerts_captain_without_a_second_reply(self):
        # With Advanced Opt-Out, Twilio has already sent its own HELP reply.
        # A custom HELP keyword like "info" must count as HELP too, or the resident
        # is told the captain was alerted when they weren't.
        response = self.reply("info", OptOutType="HELP")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("<Message>", response.get_data(as_text=True))
        self.assertEqual(self.checkin().status, "HELP")
        self.assertEqual(len(self.captain_alerts()), 1)

    def test_unclear_reply_asks_again(self):
        response = self.reply("who is this?")
        self.assertIn(copy.unclear(), response.get_data(as_text=True))
        self.assertEqual(self.checkin().status, "UNCLEAR")

    def test_same_message_sid_is_only_recorded_once(self):
        self.reply("safe", MessageSid="SMsame")
        self.reply("help", MessageSid="SMsame")
        self.assertEqual(self.checkin().status, "SAFE")

    def test_stop_and_start_mirror_twilio_opt_out(self):
        self.reply("STOP", OptOutType="STOP")
        with self.app.app_context():
            self.assertTrue(db.session.scalar(select(Contact.opted_out)))
        self.reply("START", OptOutType="START")
        with self.app.app_context():
            self.assertFalse(db.session.scalar(select(Contact.opted_out)))

    def test_unknown_number_gets_no_reply(self):
        response = self.client.post("/sms/inbound", data={"From": "+12505559999", "Body": "safe", "MessageSid": "SMx"})
        self.assertNotIn("<Message>", response.get_data(as_text=True))
        self.assertEqual(self.checkin().status, "NO_REPLY")


class WorkerSendTests(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        self.app.config["SMS_PROVIDER"] = "mock"
        self.signup()
        group = self.create_group()
        with mock.patch("app.households.routes.geocode", return_value=None):
            self.join_group()
        self.client.post(f"/api/groups/{group['id']}/checkin")

    def test_worker_sends_queued_text_and_counts_it(self):
        from app.jobs import send_pending
        from app.sms.mock_provider import MockProvider

        MockProvider.sent.clear()
        with self.app.app_context():
            self.assertEqual(send_pending(), {"sent": 1, "failed": 0, "skipped": 0})
            self.assertEqual(send_pending(), {"sent": 0, "failed": 0, "skipped": 0})  # queue is empty
            self.assertEqual(db.session.scalar(select(Message.delivery_status)), "sent")
        self.assertEqual([m["to"] for m in MockProvider.sent], [RESIDENT])
        self.assertIn("wildfire check-in", MockProvider.sent[0]["body"])
