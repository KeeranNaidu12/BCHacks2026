"""Captain signup, login, logout and profile through the JSON API.

Needs a Postgres test database (the models use PostGIS):
    TEST_DATABASE_URL=postgresql+psycopg://rollcall:...@localhost:5432/rollcall_test
"""
import os
import unittest

from sqlalchemy import select, text

from app import create_app
from app.extensions import db
from app.models import User
from app.security import decrypt_phone, normalise_phone, phone_hash

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
PASSWORD = "correct horse battery"


class NormalisePhoneTests(unittest.TestCase):
    def test_north_american_formats(self):
        for raw in ("250-555-0123", "(250) 555 0123", "2505550123", "1 250 555 0123", "+1 250-555-0123"):
            with self.subTest(raw=raw):
                self.assertEqual(normalise_phone(raw), "+12505550123")

    def test_international(self):
        self.assertEqual(normalise_phone("+44 20 7946 0958"), "+442079460958")

    def test_rejects_non_numbers(self):
        for raw in ("", "555-0123", "call me", "+12"):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                normalise_phone(raw)


@unittest.skipUnless(TEST_DATABASE_URL, "set TEST_DATABASE_URL to run database tests")
class AuthApiTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app({
            "SQLALCHEMY_DATABASE_URI": TEST_DATABASE_URL,
            "WTF_CSRF_ENABLED": False,
            "RATELIMIT_ENABLED": False,
        })
        with self.app.app_context():
            db.session.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))
            db.session.commit()
            db.drop_all()
            db.create_all()
        self.client = self.app.test_client()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    def signup(self, email="captain@example.com", phone="250-555-0123", password=PASSWORD, name="Sam Rivera"):
        return self.client.post(
            "/api/signup", json={"name": name, "email": email, "phone": phone, "password": password}
        )

    def login(self, email="captain@example.com", password=PASSWORD):
        return self.client.post("/api/login", json={"email": email, "password": password})

    def test_signup_creates_captain_with_encrypted_phone(self):
        response = self.signup(email="  Captain@Example.com ")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json()["user"]["email"], "captain@example.com")
        with self.app.app_context():
            user = db.session.scalar(select(User))
            self.assertEqual(user.name, "Sam Rivera")
            self.assertNotIn(b"2505550123", user.phone_encrypted)
            self.assertEqual(decrypt_phone(user.phone_encrypted), "+12505550123")
            self.assertEqual(user.phone_hash, phone_hash("+12505550123"))
            self.assertNotEqual(user.password_hash, PASSWORD)

    def test_signup_logs_you_in(self):
        self.signup()
        self.assertEqual(self.client.get("/api/me").get_json()["user"]["name"], "Sam Rivera")

    def test_signup_rejects_duplicate_email_and_phone(self):
        self.signup()
        self.client.post("/api/logout")
        email_taken = self.signup(phone="250-555-0199")
        phone_taken = self.signup(email="other@example.com")
        self.assertEqual(email_taken.status_code, 400)
        self.assertIn("already has an account", email_taken.get_json()["errors"]["email"][0])
        self.assertIn("already used by another captain", phone_taken.get_json()["errors"]["phone"][0])

    def test_signup_validation_errors_are_per_field(self):
        errors = self.signup(password="short", phone="555", email="nope", name="").get_json()["errors"]
        self.assertEqual(set(errors), {"name", "email", "phone", "password"})
        self.assertIn("at least 10 characters", errors["password"][0])

    def test_login_wrong_password_and_unknown_email_get_same_message(self):
        self.signup()
        self.client.post("/api/logout")
        wrong = self.login(password="nope")
        unknown = self.login(email="nobody@example.com", password="nope")
        self.assertEqual((wrong.status_code, unknown.status_code), (401, 401))
        self.assertEqual(wrong.get_json(), unknown.get_json())
        self.assertEqual(wrong.get_json()["error"], "Email or password is incorrect.")

    def test_login_then_logout(self):
        self.signup()
        self.client.post("/api/logout")
        self.assertIsNone(self.client.get("/api/me").get_json()["user"])
        self.assertEqual(self.login().status_code, 200)
        self.assertEqual(self.client.get("/api/me").get_json()["user"]["email"], "captain@example.com")
        self.assertEqual(self.client.post("/api/logout").status_code, 204)
        self.assertIsNone(self.client.get("/api/me").get_json()["user"])

    def test_logout_and_account_require_login(self):
        self.assertEqual(self.client.post("/api/logout").status_code, 401)
        response = self.client.get("/api/account")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.get_json()["error"], "Log in to continue.")

    def test_account_shows_and_updates_name_and_phone(self):
        self.signup()
        self.assertEqual(self.client.get("/api/account").get_json()["phone"], "+12505550123")
        response = self.client.put("/api/account", json={"name": "  Sam   R. ", "phone": "(778) 555-0145"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {
            "user": {"id": response.get_json()["user"]["id"], "name": "Sam R.", "email": "captain@example.com"},
            "phone": "+17785550145",
        })
        with self.app.app_context():
            user = db.session.scalar(select(User))
            self.assertEqual(user.phone_hash, phone_hash("+17785550145"))

    def test_account_rejects_another_captains_phone(self):
        self.signup(email="other@example.com", phone="604-555-0100", name="Other")
        self.client.post("/api/logout")
        self.signup()
        response = self.client.put("/api/account", json={"name": "Sam Rivera", "phone": "604-555-0100"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("already used by another captain", response.get_json()["errors"]["phone"][0])

    def test_csrf_token_is_required_and_works(self):
        self.app.config["WTF_CSRF_ENABLED"] = True
        rejected = self.signup()
        self.assertEqual(rejected.status_code, 400)
        self.assertEqual(rejected.headers.get("X-CSRF-Error"), "1")
        token = self.client.get("/api/csrf").get_json()["csrfToken"]
        accepted = self.client.post(
            "/api/signup",
            json={"name": "Sam", "email": "captain@example.com", "phone": "250-555-0123", "password": PASSWORD},
            headers={"X-CSRFToken": token},
        )
        self.assertEqual(accepted.status_code, 201)
