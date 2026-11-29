"""Captain check-in API: login and CSRF are enforced. Runs without a database."""
import unittest

from app import create_app


class CheckinApiGuardTests(unittest.TestCase):
    def setUp(self):
        app = create_app({"TESTING": True, "RATELIMIT_ENABLED": False,
                          "RATELIMIT_STORAGE_URI": "memory://"})
        self.client = app.test_client()

    def test_dashboard_data_needs_login(self):
        resp = self.client.get("/api/groups/1/checkin")
        self.assertEqual(resp.status_code, 401)
        self.assertIn("error", resp.get_json())

    def test_start_needs_csrf_token(self):
        resp = self.client.post("/api/groups/1/checkin", json={})
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.headers.get("X-CSRF-Error"), "1")

    def test_mark_needs_csrf_token(self):
        resp = self.client.post("/api/checkins/1/status", json={"status": "SAFE"})
        self.assertEqual(resp.status_code, 400)


if __name__ == "__main__":
    unittest.main()
