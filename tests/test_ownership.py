"""A captain can only see and change their own groups.

Database tests need TEST_DATABASE_URL (see tests/conftest.py).
"""
from flask_login import login_user
from werkzeug.exceptions import HTTPException

from app.extensions import db
from app.models import Group, User
from app.security import require_group_owner
from conftest import DatabaseTestCase


class GroupApiOwnershipTests(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        self.owner = self.captain_client("owner@example.com", "250-555-0101", name="Owner")
        self.other = self.captain_client("other@example.com", "250-555-0102", name="Other")
        self.group = self.create_group(client=self.owner)
        self.url = f"/api/groups/{self.group['id']}"

    def test_owner_can_view_edit_and_delete(self):
        self.assertEqual(self.owner.get(self.url).status_code, 200)
        self.assertEqual(self.owner.put(self.url, json={"name": "Maple St", "joinKeyword": "MAPLE"}).status_code, 200)
        self.assertEqual(self.owner.delete(self.url).status_code, 204)

    def test_other_captain_gets_404_for_everything(self):
        responses = {
            "view": self.other.get(self.url),
            "edit": self.other.put(self.url, json={"name": "Mine now", "joinKeyword": "MINE"}),
            "delete": self.other.delete(self.url),
        }
        for action, response in responses.items():
            with self.subTest(action=action):
                self.assertEqual(response.status_code, 404)
                self.assertEqual(response.get_json(), {"error": "Not found."})
        # Nothing changed.
        self.assertEqual(self.owner.get(self.url).get_json()["group"]["name"], "Maple Street")

    def test_someone_elses_group_looks_the_same_as_a_missing_one(self):
        missing = self.other.get("/api/groups/999999")
        not_theirs = self.other.get(self.url)
        self.assertEqual((missing.status_code, missing.get_json()), (not_theirs.status_code, not_theirs.get_json()))

    def test_list_only_shows_your_own_groups(self):
        self.create_group(name="Oak Avenue", join_keyword="OAK", client=self.other)
        self.assertEqual([g["name"] for g in self.owner.get("/api/groups").get_json()["groups"]], ["Maple Street"])
        self.assertEqual([g["name"] for g in self.other.get("/api/groups").get_json()["groups"]], ["Oak Avenue"])

    def test_logged_out_gets_401(self):
        anonymous = self.app.test_client()
        for method, url in (("get", "/api/groups"), ("post", "/api/groups"), ("get", self.url),
                            ("put", self.url), ("delete", self.url)):
            with self.subTest(method=method, url=url):
                response = getattr(anonymous, method)(url, json={})
                self.assertEqual(response.status_code, 401)
                self.assertEqual(response.get_json(), {"error": "Log in to continue."})


class HouseholdOwnershipTests(DatabaseTestCase):
    """Households belong to a group, so only that group's captain can see or change them."""

    def setUp(self):
        super().setUp()
        self.owner = self.captain_client("owner@example.com", "250-555-0101", name="Owner")
        self.other = self.captain_client("other@example.com", "250-555-0102", name="Other")
        self.group = self.create_group(client=self.owner)
        self.household_id = self.add_household(self.group["id"])
        self.list_url = f"/api/groups/{self.group['id']}/households"
        self.url = f"/api/households/{self.household_id}"

    def test_owner_can_list_view_edit_and_remove(self):
        self.assertEqual(len(self.owner.get(self.list_url).get_json()["households"]), 1)
        self.assertEqual(self.owner.get(self.url).status_code, 200)
        self.assertEqual(self.owner.put(self.url, json={"address": "1 New Rd"}).status_code, 200)
        self.assertEqual(self.owner.delete(self.url).status_code, 204)

    def test_other_captain_gets_404_and_never_sees_phone_numbers(self):
        responses = {
            "list": self.other.get(self.list_url),
            "view": self.other.get(self.url),
            "edit": self.other.put(self.url, json={"address": "Mine now"}),
            "remove": self.other.delete(self.url),
        }
        for action, response in responses.items():
            with self.subTest(action=action):
                self.assertEqual(response.status_code, 404)
                self.assertNotIn("555", response.get_data(as_text=True))
        self.assertEqual(self.owner.get(self.url).get_json()["household"]["address"], "123 Maple St, Kelowna, BC")

    def test_logged_out_gets_401(self):
        anonymous = self.app.test_client()
        for method, url in (("get", self.list_url), ("get", self.url), ("put", self.url), ("delete", self.url)):
            with self.subTest(method=method, url=url):
                self.assertEqual(getattr(anonymous, method)(url, json={}).status_code, 401)


class RequireGroupOwnerTests(DatabaseTestCase):
    """The helper itself, as B's check-in routes call it (with a Group or an id)."""

    def setUp(self):
        super().setUp()
        self.signup(email="owner@example.com", phone="250-555-0101")
        self.group_id = self.create_group()["id"]
        self.signup(email="other@example.com", phone="250-555-0102")
        self.context = self.app.test_request_context()
        self.context.push()

    def tearDown(self):
        # Close this test's request (and its database session) before the tables are dropped,
        # or the open transaction blocks DROP TABLE.
        db.session.remove()
        self.context.pop()
        super().tearDown()

    def _as(self, email):
        """Log `email` in for the current request."""
        login_user(db.session.scalar(db.select(User).where(User.email == email)))

    def _status(self, group):
        try:
            require_group_owner(group)
        except HTTPException as error:
            # The 401 is raised with the full JSON response attached, so read its status from there.
            return error.response.status_code if error.response is not None else error.code
        return 200

    def test_returns_the_group_for_its_captain(self):
        self._as("owner@example.com")
        group = db.session.get(Group, self.group_id)
        self.assertIs(require_group_owner(group), group)
        self.assertEqual(require_group_owner(self.group_id).id, self.group_id)

    def test_404_for_another_captain_or_a_missing_group(self):
        self._as("other@example.com")
        self.assertEqual(self._status(db.session.get(Group, self.group_id)), 404)
        self.assertEqual(self._status(self.group_id), 404)
        self.assertEqual(self._status(999999), 404)
        self.assertEqual(self._status(None), 404)

    def test_401_when_logged_out(self):
        self.assertEqual(self._status(self.group_id), 401)
