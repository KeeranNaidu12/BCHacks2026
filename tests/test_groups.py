"""Creating, listing, editing and deleting groups through the JSON API.

Who may do it is covered in test_ownership.py.
Database tests need TEST_DATABASE_URL (see tests/conftest.py).
"""
from sqlalchemy import func, select

from app.extensions import db
from app.models import Event, Group, Household
from conftest import DatabaseTestCase


class GroupApiTests(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        self.signup()

    def post(self, name="Maple Street", join_keyword="MAPLE"):
        return self.client.post("/api/groups", json={"name": name, "joinKeyword": join_keyword})

    def test_create_cleans_up_name_and_keyword(self):
        response = self.post(name="  Maple   Street ", join_keyword=" maple2 ")
        self.assertEqual(response.status_code, 201)
        group = response.get_json()["group"]
        self.assertEqual((group["name"], group["joinKeyword"]), ("Maple Street", "MAPLE2"))
        self.assertEqual((group["householdCount"], group["checkInActive"]), (0, False))

    def test_create_validation_errors_are_per_field(self):
        errors = self.post(name="   ", join_keyword="no spaces").get_json()["errors"]
        self.assertEqual(set(errors), {"name", "joinKeyword"})
        for bad in ("AB", "X" * 21, "MAPLE-ST", ""):
            with self.subTest(keyword=bad):
                response = self.post(join_keyword=bad)
                self.assertEqual(response.status_code, 400)
                self.assertIn("3 to 20 letters or numbers", response.get_json()["errors"]["joinKeyword"][0])
        self.assertEqual(self.post(name="x" * 121).status_code, 400)

    def test_keyword_cant_be_a_reply_word(self):
        for word in ("safe", "HELP", "Stop", "away"):
            with self.subTest(word=word):
                response = self.post(join_keyword=word)
                self.assertEqual(response.status_code, 400)
                self.assertIn("used for replies", response.get_json()["errors"]["joinKeyword"][0])

    def test_keyword_must_be_unique_across_all_captains(self):
        self.post()
        other = self.captain_client("other@example.com", "250-555-0199")
        response = other.post("/api/groups", json={"name": "Also Maple", "joinKeyword": "maple"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("already uses that keyword", response.get_json()["errors"]["joinKeyword"][0])

    def test_list_in_creation_order_with_household_counts(self):
        maple = self.create_group()
        self.create_group(name="Oak Avenue", join_keyword="OAK")
        with self.app.app_context():
            db.session.add_all([Household(group_id=maple["id"], address=f"{n} Maple St") for n in (1, 2)])
            db.session.commit()
        groups = self.client.get("/api/groups").get_json()["groups"]
        self.assertEqual([(g["name"], g["householdCount"]) for g in groups], [("Maple Street", 2), ("Oak Avenue", 0)])

    def test_view_one_group(self):
        group = self.create_group()
        response = self.client.get(f"/api/groups/{group['id']}")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["group"], group)

    def test_edit_name_and_keyword(self):
        group = self.create_group()
        response = self.client.put(f"/api/groups/{group['id']}", json={"name": "Maple St", "joinKeyword": "maplest"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["group"]["joinKeyword"], "MAPLEST")

    def test_edit_can_keep_its_own_keyword_but_not_take_anothers(self):
        maple = self.create_group()
        self.create_group(name="Oak Avenue", join_keyword="OAK")
        url = f"/api/groups/{maple['id']}"
        self.assertEqual(self.client.put(url, json={"name": "Maple St", "joinKeyword": "MAPLE"}).status_code, 200)
        self.assertEqual(self.client.put(url, json={"name": "Maple St", "joinKeyword": "OAK"}).status_code, 400)

    def test_delete_removes_group_and_its_households(self):
        group = self.create_group()
        with self.app.app_context():
            db.session.add(Household(group_id=group["id"], address="1 Maple St"))
            db.session.commit()
        self.assertEqual(self.client.delete(f"/api/groups/{group['id']}").status_code, 204)
        self.assertEqual(self.client.get(f"/api/groups/{group['id']}").status_code, 404)
        with self.app.app_context():
            self.assertEqual(db.session.scalar(select(func.count(Group.id))), 0)
            self.assertEqual(db.session.scalar(select(func.count(Household.id))), 0)

    def test_cant_delete_during_a_check_in(self):
        group = self.create_group()
        with self.app.app_context():
            db.session.add(Event(group_id=group["id"]))
            db.session.commit()
        self.assertTrue(self.client.get(f"/api/groups/{group['id']}").get_json()["group"]["checkInActive"])
        response = self.client.delete(f"/api/groups/{group['id']}")
        self.assertEqual(response.status_code, 409)
        self.assertIn("All clear", response.get_json()["error"])
