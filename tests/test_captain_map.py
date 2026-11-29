"""Ownership, empty-state and map distance tests. DB tests use the test database."""
from unittest.mock import patch

from sqlalchemy import select

from app.dashboard.wildfires import distance_km, nearby_fires
from app.extensions import db
from app.jobs import send_pending
from app.models import CheckIn, Contact, Event, Flag
from app.sms import SMSError
from app.sms.mock_provider import MockProvider
from conftest import DatabaseTestCase
import unittest


class FireDistanceTests(unittest.TestCase):
    def test_distance_and_order(self):
        self.assertAlmostEqual(distance_km((49, -119), (49, -119)), 0)
        self.assertAlmostEqual(distance_km((0, 0), (0, 1)), 111.19, places=2)
        fires = [{'id':'far','lat':52,'lng':-119}, {'id':'near','lat':49.1,'lng':-119}]
        self.assertEqual(nearby_fires((49,-119), fires)[0]['id'], 'near')


class CaptainMapTests(DatabaseTestCase):
    def test_owner_only_and_empty_group(self):
        self.signup()
        group = self.create_group()
        path = f"/api/groups/{group['id']}/map"
        response = self.client.get(path)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        self.assertEqual(response.json['households'], [])
        self.assertIsNone(response.json['center'])
        self.assertIsNone(response.json['event'])
        with patch('app.dashboard.routes.fetch_fires') as fetch:
            self.assertEqual(self.client.get(path+'/fires').json['state'], 'no_location')
            fetch.assert_not_called()
        other = self.captain_client('other@example.com','250-555-0124')
        self.assertEqual(other.get(path).status_code, 404)
        self.assertEqual(other.get(path+'/fires').status_code, 404)
        self.logout()
        self.assertEqual(self.client.get(path).status_code, 401)
        self.assertEqual(self.client.get(path+'/fires').status_code, 401)


class DashboardDetailTests(DatabaseTestCase):
    """What the captain sees per household during a check-in: texts, escalation, notes, reply time."""

    def setUp(self):
        super().setUp()
        self.app.config["SMS_PROVIDER"] = "mock"
        self.signup()
        self.group_id = self.create_group()["id"]
        self.sent_id = self.add_household(self.group_id, address="1 Sent St, Kelowna", phone="250-555-0201",
                                          notes="Use the side door")
        self.failed_id = self.add_household(self.group_id, address="2 Failed St, Kelowna", phone="250-555-0202")
        self.skipped_id = self.add_household(self.group_id, address="3 Skipped St, Kelowna", phone="250-555-0203")
        with self.app.app_context():
            contact = db.session.scalar(select(Contact).where(Contact.household_id == self.skipped_id))
            contact.opted_out = True  # replied STOP earlier
            db.session.commit()
        self.assertEqual(self.client.post(f"/api/groups/{self.group_id}/checkin").status_code, 201)

    def send_texts(self):
        """Run the worker's sender, with the text to the failed household's number failing."""
        def send(to, body):
            if to.endswith("0202"):
                raise SMSError("carrier rejected the number")
            return "SM-fake"
        with self.app.app_context(), patch.object(MockProvider, "send", side_effect=send):
            send_pending()

    def homes(self):
        data = self.client.get(f"/api/groups/{self.group_id}/map").get_json()
        return {h["id"]: h for h in data["households"]}, data

    def test_shows_how_each_text_went(self):
        homes, _ = self.homes()
        self.assertEqual(homes[self.sent_id]["delivery"], "queued")  # the worker hasn't run yet
        self.send_texts()
        homes, _ = self.homes()
        self.assertEqual(homes[self.sent_id]["delivery"], "sent")
        self.assertEqual(homes[self.failed_id]["delivery"], "failed")
        self.assertEqual(homes[self.skipped_id]["delivery"], "skipped")

    def test_shows_notes_start_time_and_reply_time(self):
        homes, data = self.homes()
        self.assertEqual(homes[self.sent_id]["notes"], "Use the side door")
        self.assertIsNotNone(data["event"]["startedAt"])
        self.assertIsNone(homes[self.sent_id]["repliedAt"])
        reply = self.app.test_client().post("/sms/inbound", data={"From": "+12505550201", "Body": "SAFE"})
        self.assertEqual(reply.status_code, 200)
        homes, _ = self.homes()
        self.assertIsNotNone(homes[self.sent_id]["repliedAt"])
        self.assertIsNone(homes[self.failed_id]["repliedAt"])

    def test_shows_the_escalation_stage(self):
        with self.app.app_context():
            checkins = {c.household_id: c for c in db.session.scalars(select(CheckIn))}
            checkins[self.failed_id].reminders_sent = 1
            checkins[self.skipped_id].reminders_sent = 2
            db.session.commit()
        homes, _ = self.homes()
        self.assertIsNone(homes[self.sent_id]["escalation"])
        self.assertEqual(homes[self.failed_id]["escalation"], "reminded")
        self.assertEqual(homes[self.skipped_id]["escalation"], "captainAlerted")


class ResolveFlagTests(DatabaseTestCase):
    """The captain dismisses a resident report once it's dealt with."""

    def setUp(self):
        super().setUp()
        self.app.config["SMS_PROVIDER"] = "mock"
        self.signup()
        self.group_id = self.create_group()["id"]
        household_id = self.add_household(self.group_id)
        self.assertEqual(self.client.post(f"/api/groups/{self.group_id}/checkin").status_code, 201)
        with self.app.app_context():
            event = db.session.scalar(select(Event))
            flag = Flag(event_id=event.id, reported_by_household_id=household_id,
                        kind="pet_left_behind", text="dog still in the house")
            db.session.add(flag)
            db.session.commit()
            self.flag_id = flag.id

    def flags(self):
        return self.client.get(f"/api/groups/{self.group_id}/map").get_json()["flags"]

    def test_dismissed_reports_leave_the_dashboard(self):
        self.assertEqual([f["id"] for f in self.flags()], [self.flag_id])
        self.assertEqual(self.client.post(f"/api/flags/{self.flag_id}/resolve").status_code, 204)
        self.assertEqual(self.flags(), [])
        with self.app.app_context():
            self.assertTrue(db.session.get(Flag, self.flag_id).resolved)  # kept, just hidden

    def test_only_the_groups_captain_can_dismiss(self):
        other = self.captain_client("other@example.com", "250-555-0124")
        self.assertEqual(other.post(f"/api/flags/{self.flag_id}/resolve").status_code, 404)
        self.assertEqual(self.client.post("/api/flags/999999/resolve").status_code, 404)
        self.logout()
        self.assertEqual(self.client.post(f"/api/flags/{self.flag_id}/resolve").status_code, 401)
        with self.app.app_context():
            self.assertFalse(db.session.get(Flag, self.flag_id).resolved)
