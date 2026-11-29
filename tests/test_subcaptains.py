"""Sub-captains: other captains who help run a group's check-ins.

They can see the dashboard and households, run check-ins and get alerts. Only the group's
captain can change the group, its households or its sub-captains.
"""
from sqlalchemy import select

from app.checkins.service import get_alert_recipients
from app.extensions import db
from app.models import Event, Flag, Group, SubCaptain
from conftest import DatabaseTestCase


class SubCaptainTests(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        self.app.config["SMS_PROVIDER"] = "mock"
        self.signup()  # the captain, logged in on self.client
        self.group_id = self.create_group()["id"]
        self.household_id = self.add_household(self.group_id)
        self.sub = self.captain_client("sub@example.com", "250-555-0130", name="Pat Helper")
        self.stranger = self.captain_client("stranger@example.com", "250-555-0131", name="Stranger")
        self.base = f"/api/groups/{self.group_id}/subcaptains"

    def add_sub(self, email="sub@example.com"):
        return self.client.post(self.base, json={"email": email})

    def sub_user_id(self):
        return self.add_sub().get_json()["subCaptain"]["userId"]

    # ---------- Adding and removing ----------

    def test_captain_adds_lists_and_removes_a_sub_captain(self):
        response = self.add_sub(" SUB@example.com ")
        self.assertEqual(response.status_code, 201)
        sub = response.get_json()["subCaptain"]
        self.assertEqual((sub["name"], sub["email"]), ("Pat Helper", "sub@example.com"))
        self.assertEqual([s["email"] for s in self.client.get(self.base).get_json()["subCaptains"]], ["sub@example.com"])

        self.assertEqual(self.client.delete(f"{self.base}/{sub['userId']}").status_code, 204)
        self.assertEqual(self.client.get(self.base).get_json()["subCaptains"], [])

    def test_explains_who_cant_be_added(self):
        cases = [
            ("", "Enter their email"),
            ("nobody@example.com", "No FireWatch captain has that email"),
            ("captain@example.com", "already this group's captain"),
        ]
        for email, message in cases:
            with self.subTest(email=email):
                response = self.add_sub(email)
                self.assertEqual(response.status_code, 400)
                self.assertIn(message, response.get_json()["errors"]["email"][0])
        self.assertEqual(self.add_sub().status_code, 201)
        again = self.add_sub()
        self.assertEqual(again.status_code, 400)
        self.assertIn("already a sub-captain", again.get_json()["errors"]["email"][0])

    def test_only_the_captain_manages_sub_captains(self):
        sub_id = self.sub_user_id()
        for client in (self.sub, self.stranger):
            with self.subTest(client=client):
                self.assertEqual(client.get(self.base).status_code, 404)
                self.assertEqual(client.post(self.base, json={"email": "stranger@example.com"}).status_code, 404)
        self.assertEqual(self.stranger.delete(f"{self.base}/{sub_id}").status_code, 404)
        self.logout()
        self.assertEqual(self.client.get(self.base).status_code, 401)

    def test_a_sub_captain_can_step_down_but_not_remove_others(self):
        sub_id = self.sub_user_id()
        stranger_id = self.add_sub("stranger@example.com").get_json()["subCaptain"]["userId"]
        self.assertEqual(self.sub.delete(f"{self.base}/{stranger_id}").status_code, 404)
        self.assertEqual(self.sub.delete(f"{self.base}/{sub_id}").status_code, 204)
        self.assertEqual(self.sub.get(f"/api/groups/{self.group_id}/map").status_code, 404)  # access gone
        self.assertEqual(self.stranger.get(f"/api/groups/{self.group_id}/map").status_code, 200)  # still there

    # ---------- What a sub-captain can do ----------

    def test_the_group_shows_in_their_list_as_sub_captain(self):
        self.sub_user_id()
        groups = self.sub.get("/api/groups").get_json()["groups"]
        self.assertEqual([(g["id"], g["role"]) for g in groups], [(self.group_id, "subcaptain")])
        self.assertEqual(self.client.get("/api/groups").get_json()["groups"][0]["role"], "captain")
        self.assertEqual(self.stranger.get("/api/groups").get_json()["groups"], [])

    def test_a_sub_captain_can_run_a_check_in(self):
        self.sub_user_id()
        snapshot = self.sub.get(f"/api/groups/{self.group_id}/map")
        self.assertEqual(snapshot.status_code, 200)
        self.assertEqual(snapshot.get_json()["group"]["role"], "subcaptain")
        self.assertEqual(self.sub.get(f"/api/groups/{self.group_id}/map/fires").status_code, 200)

        started = self.sub.post(f"/api/groups/{self.group_id}/checkin")
        self.assertEqual(started.status_code, 201)
        event_id = started.get_json()["event"]["id"]
        checkin_id = self.sub.get(f"/api/groups/{self.group_id}/map").get_json()["households"][0]["checkinId"]
        self.assertEqual(self.sub.post(f"/api/checkins/{checkin_id}/status", json={"status": "SAFE"}).status_code, 200)

        with self.app.app_context():
            flag = Flag(event_id=event_id, kind="pet_left_behind", text="dog inside")
            db.session.add(flag)
            db.session.commit()
            flag_id = flag.id
        self.assertEqual(self.sub.post(f"/api/flags/{flag_id}/resolve").status_code, 204)
        self.assertEqual(self.sub.post(f"/api/events/{event_id}/all-clear").status_code, 200)

    def test_a_sub_captain_sees_households_to_call_but_cant_change_them(self):
        self.sub_user_id()
        listing = self.sub.get(f"/api/groups/{self.group_id}/households")
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(listing.get_json()["group"]["role"], "subcaptain")
        self.assertIsNotNone(listing.get_json()["households"][0]["phone"])
        household = f"/api/households/{self.household_id}"
        self.assertEqual(self.sub.get(household).status_code, 404)
        self.assertEqual(self.sub.put(household, json={"address": "1 New Rd"}).status_code, 404)
        self.assertEqual(self.sub.delete(household).status_code, 404)

    def test_a_sub_captain_cant_change_the_group(self):
        self.sub_user_id()
        group = f"/api/groups/{self.group_id}"
        self.assertEqual(self.sub.get(group).status_code, 404)
        self.assertEqual(self.sub.put(group, json={"name": "Mine now", "joinKeyword": "MINE"}).status_code, 404)
        self.assertEqual(self.sub.delete(group).status_code, 404)
        self.assertEqual(self.sub.post(f"{group}/map/training", json={}).status_code, 404)  # captain's practice tool

    def test_strangers_still_cant_see_anything(self):
        self.sub_user_id()
        self.assertEqual(self.stranger.get(f"/api/groups/{self.group_id}/map").status_code, 404)
        self.assertEqual(self.stranger.get(f"/api/groups/{self.group_id}/households").status_code, 404)
        self.assertEqual(self.stranger.post(f"/api/groups/{self.group_id}/checkin").status_code, 404)

    # ---------- Alerts ----------

    def test_alerts_go_to_the_captain_and_every_sub_captain(self):
        self.sub_user_id()
        self.client.post(f"/api/groups/{self.group_id}/checkin")
        with self.app.app_context():
            event = db.session.scalar(select(Event))
            self.assertEqual(get_alert_recipients(event), ["+12505550123", "+12505550130"])  # captain first

    def test_a_household_help_reaches_the_sub_captain_too(self):
        self.sub_user_id()
        self.client.post(f"/api/groups/{self.group_id}/checkin")
        self.app.test_client().post("/sms/inbound", data={"From": "+12505550200", "Body": "HELP"})
        from app.jobs import send_pending
        from app.sms.mock_provider import MockProvider
        MockProvider.sent.clear()
        with self.app.app_context():
            send_pending()
        alerts = [m["to"] for m in MockProvider.sent if "replied HELP" in m["body"]]
        self.assertEqual(sorted(alerts), ["+12505550123", "+12505550130"])

    # ---------- Clean-up ----------

    def test_deleting_the_group_or_the_user_removes_the_link(self):
        self.sub_user_id()
        with self.app.app_context():
            self.assertEqual(db.session.scalar(select(SubCaptain).where(SubCaptain.group_id == self.group_id)) is not None, True)
        self.assertEqual(self.client.delete(f"/api/groups/{self.group_id}").status_code, 204)
        with self.app.app_context():
            self.assertIsNone(db.session.get(Group, self.group_id))
            self.assertEqual(db.session.scalars(select(SubCaptain)).all(), [])
