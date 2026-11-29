"""Captain signup, login and logout.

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
class AuthFlowTests(unittest.TestCase):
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
            "/signup", data={"name": name, "email": email, "phone": phone, "password": password}
        )

    def test_signup_creates_captain_with_encrypted_phone(self):
        response = self.signup(email="  Captain@Example.com ")
        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            user = db.session.scalar(select(User))
            self.assertEqual(user.email, "captain@example.com")
            self.assertEqual(user.name, "Sam Rivera")
            self.assertNotIn(b"2505550123", user.phone_encrypted)
            self.assertEqual(decrypt_phone(user.phone_encrypted), "+12505550123")
            self.assertEqual(user.phone_hash, phone_hash("+12505550123"))
            self.assertNotEqual(user.password_hash, PASSWORD)

    def test_signup_rejects_duplicate_email_and_phone(self):
        self.signup()
        self.client.post("/logout")
        self.assertIn(b"already has an account", self.signup(phone="250-555-0199").data)
        self.assertIn(b"already used by another captain", self.signup(email="other@example.com").data)

    def test_signup_rejects_short_password(self):
        self.assertIn(b"at least 10 characters", self.signup(password="short").data)

    def test_login_wrong_password_and_unknown_email_get_same_message(self):
        self.signup()
        self.client.post("/logout")
        wrong = self.client.post("/login", data={"email": "captain@example.com", "password": "nope"})
        unknown = self.client.post("/login", data={"email": "nobody@example.com", "password": "nope"})
        self.assertIn(b"Email or password is incorrect", wrong.data)
        self.assertIn(b"Email or password is incorrect", unknown.data)

    def test_login_then_logout(self):
        self.signup()
        self.client.post("/logout")
        response = self.client.post("/login", data={"email": "captain@example.com", "password": PASSWORD})
        self.assertEqual(response.status_code, 302)
        self.assertIn(b"Sam Rivera", self.client.get("/").data)
        self.assertEqual(self.client.get("/logout").status_code, 405)
        self.client.post("/logout")
        self.assertNotIn(b"Sam Rivera", self.client.get("/").data)

    def test_login_ignores_next_to_other_sites(self):
        self.signup()
        self.client.post("/logout")
        response = self.client.post(
            "/login?next=//evil.example",
            data={"email": "captain@example.com", "password": PASSWORD},
        )
        self.assertEqual(response.headers["Location"], "/")

    def test_csrf_is_required(self):
        self.app.config["WTF_CSRF_ENABLED"] = True
        response = self.client.post("/login", data={"email": "captain@example.com", "password": PASSWORD})
        self.assertEqual(response.status_code, 400)

    def test_profile_requires_login(self):
        response = self.client.get("/account")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers["Location"])

    def test_profile_shows_and_updates_name_and_phone(self):
        self.signup()
        page = self.client.get("/account").data
        self.assertIn(b"Sam Rivera", page)
        self.assertIn(b"+12505550123", page)

        response = self.client.post("/account", data={"name": "  Sam   R. ", "phone": "(778) 555-0145"})
        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            user = db.session.scalar(select(User))
            self.assertEqual(user.name, "Sam R.")
            self.assertEqual(decrypt_phone(user.phone_encrypted), "+17785550145")
            self.assertEqual(user.phone_hash, phone_hash("+17785550145"))

    def test_profile_rejects_another_captains_phone(self):
        self.signup(email="other@example.com", phone="604-555-0100", name="Other")
        self.client.post("/logout")
        self.signup()
        response = self.client.post("/account", data={"name": "Sam Rivera", "phone": "604-555-0100"})
        self.assertIn(b"already used by another captain", response.data)
