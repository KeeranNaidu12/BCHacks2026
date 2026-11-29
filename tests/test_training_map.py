import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app import create_app
from app.extensions import login_manager


class TrainingMapTests(unittest.TestCase):
    path = "/api/groups/3/map/training"
    locations = {"start": [-121.443, 52.923], "destination": [-121.429, 52.923]}

    def setUp(self):
        self.client = create_app({
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
            "WTF_CSRF_ENABLED": True,
            "RATELIMIT_ENABLED": False,
        }).test_client()

    def post(self, locations):
        token = self.client.get("/api/csrf").json["csrfToken"]
        return self.client.post(self.path, json=locations, headers={"X-CSRFToken": token})

    def test_replay_requires_csrf_and_login(self):
        missing_token = self.client.post(self.path, json=self.locations)
        self.assertEqual(missing_token.status_code, 400)
        self.assertEqual(missing_token.headers["X-CSRF-Error"], "1")
        self.assertEqual(self.post(self.locations).status_code, 401)

    def test_only_the_group_owner_can_run_a_replay_without_saving_it(self):
        captain = SimpleNamespace(id=2, is_authenticated=True)
        group = SimpleNamespace(captain_id=1)
        with self.client.session_transaction() as session:
            session["_user_id"] = str(captain.id)
        with patch.object(login_manager, "_user_callback", return_value=captain), patch(
            "app.security.db.session.get", return_value=group
        ), patch("app.dashboard.routes.db.session.commit") as commit:
            self.assertEqual(self.post(self.locations).status_code, 404)
            group.captain_id = captain.id
            invalid = self.post({"destination": self.locations["destination"]})
            self.assertEqual(invalid.status_code, 400)
            self.assertIn("Starting location", invalid.json["error"])
            replay = self.post(self.locations)
            self.assertEqual(replay.status_code, 200)
            self.assertEqual(replay.headers["Cache-Control"], "no-store")
            self.assertEqual(replay.json["start"], self.locations["start"])
            self.assertEqual(replay.json["destination"], self.locations["destination"])
            commit.assert_not_called()
