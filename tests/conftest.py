"""Shared test setup. Import it in a test file with `from conftest import DatabaseTestCase`.

Works with `python -m unittest discover tests` (and with pytest, which also loads this file).
Database tests need a Postgres test database with PostGIS, set in the environment:
    TEST_DATABASE_URL=postgresql+psycopg://rollcall:...@localhost:5432/rollcall_test
Without it they are skipped, not failed.
"""
import logging
import os
import unittest

from sqlalchemy import text

from app import create_app
from app.extensions import db
from app.models import Group, Household

# Some tests make things fail on purpose (a bad AI answer, a rejected text) and the app logs a
# warning. Without a handler Python prints those to the terminal; this keeps the output clean.
# Tests that check for a log message use assertLogs, which still sees them.
logging.getLogger().addHandler(logging.NullHandler())

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
PASSWORD = "correct horse battery"


@unittest.skipUnless(TEST_DATABASE_URL, "set TEST_DATABASE_URL to run database tests")
class DatabaseTestCase(unittest.TestCase):
    """A fresh, empty database and a test client for every test.

    CSRF and rate limits are off so tests can call the API directly; test_auth.py
    turns CSRF back on to check it.
    """

    def setUp(self):
        self.app = create_app({
            "SQLALCHEMY_DATABASE_URI": TEST_DATABASE_URL,
            "WTF_CSRF_ENABLED": False,
            "RATELIMIT_ENABLED": False,
            "GEOCODER": "none",  # never call the real geocoder from tests
            "AI_PROVIDER": "none",  # never call the real AI from tests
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
            db.engine.dispose()  # close this test's connections, or Python warns about them

    # ---------- Captains ----------

    def signup(self, email="captain@example.com", phone="250-555-0123", password=PASSWORD, name="Sam Rivera",
               client=None):
        """Create a captain through the API. The client is left logged in as them."""
        return (client or self.client).post(
            "/api/signup", json={"name": name, "email": email, "phone": phone, "password": password}
        )

    def login(self, email="captain@example.com", password=PASSWORD, client=None):
        return (client or self.client).post("/api/login", json={"email": email, "password": password})

    def logout(self, client=None):
        return (client or self.client).post("/api/logout")

    def captain_client(self, email, phone, name="Captain"):
        """A separate browser session logged in as a new captain, for two-captain tests."""
        client = self.app.test_client()
        response = self.signup(email=email, phone=phone, name=name, client=client)
        self.assertEqual(response.status_code, 201, response.get_json())
        return client

    # ---------- Groups ----------

    def create_group(self, name="Maple Street", join_keyword="MAPLE", client=None):
        """Create a group through the API and return its JSON."""
        response = (client or self.client).post("/api/groups", json={"name": name, "joinKeyword": join_keyword})
        self.assertEqual(response.status_code, 201, response.get_json())
        return response.get_json()["group"]

    # ---------- Households ----------

    def join_group(self, join_keyword="MAPLE", address="123 Maple St, Kelowna, BC", phone="250-555-0200", **extra):
        """A resident joins through the public form (no login). Returns the response."""
        body = {"joinKeyword": join_keyword, "address": address, "phone": phone, "consent": True, **extra}
        return self.app.test_client().post("/api/join", json=body)

    def add_household(self, group_id, **extra):
        """Join a group by id and return the new household's id (as its captain sees it)."""
        with self.app.app_context():
            keyword = db.session.get(Group, group_id).join_keyword
        response = self.join_group(join_keyword=keyword, **extra)
        self.assertEqual(response.status_code, 201, response.get_json())
        with self.app.app_context():
            return db.session.scalar(db.select(Household.id).order_by(Household.id.desc()))
