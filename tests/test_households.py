"""Residents joining a group, and captains managing households, through the JSON API.

Who may manage which household is covered in test_ownership.py.
Database tests need TEST_DATABASE_URL (see tests/conftest.py).
"""
from unittest import mock

from sqlalchemy import func, select

from app.extensions import db
from app.models import Contact, Event, Household
from app.security import decrypt_phone, phone_hash
from conftest import DatabaseTestCase

KELOWNA = (49.8880, -119.4960)


class JoinTests(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        self.signup()
        self.group = self.create_group()

    def test_join_saves_household_with_encrypted_phones(self):
        response = self.join_group(
            join_keyword="  maple ", address=" 123  Maple St, Kelowna ", phone="(250) 555-0200",
            backupPhone="250-555-0299", needsMobility=True, hasPets=True, notes=" Side door ",
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json(), {"groupName": "Maple Street", "address": "123 Maple St, Kelowna"})
        with self.app.app_context():
            household = db.session.scalar(select(Household))
            self.assertEqual(household.group_id, self.group["id"])
            self.assertTrue(household.needs_mobility and household.has_pets)
            self.assertFalse(household.needs_no_vehicle or household.needs_medical_equipment)
            self.assertEqual(household.notes, "Side door")
            main, backup = sorted(household.contacts, key=lambda c: c.is_backup)
            self.assertEqual(decrypt_phone(main.phone_encrypted), "+12505550200")
            self.assertNotIn(b"2505550200", main.phone_encrypted)
            self.assertEqual(main.phone_hash, phone_hash("+12505550200"))
            self.assertEqual((backup.is_backup, decrypt_phone(backup.phone_encrypted)), (True, "+12505550299"))

    def test_join_response_never_includes_phone_numbers(self):
        self.assertNotIn("555", self.join_group().get_data(as_text=True))

    def test_join_needs_no_login(self):
        self.logout()
        self.assertEqual(self.join_group().status_code, 201)

    def test_validation_errors_are_per_field(self):
        response = self.app.test_client().post("/api/join", json={"joinKeyword": "NOPE", "phone": "123"})
        self.assertEqual(response.status_code, 400)
        errors = response.get_json()["errors"]
        self.assertEqual(set(errors), {"joinKeyword", "address", "phone", "consent"})
        self.assertIn("couldn't find a group", errors["joinKeyword"][0])

    def test_consent_must_be_exactly_true(self):
        for consent in (False, "yes", 1, None):
            with self.subTest(consent=consent):
                self.assertEqual(self.join_group(consent=consent).status_code, 400)

    def test_main_phone_can_only_belong_to_one_household(self):
        self.join_group()
        again = self.join_group(address="9 Other Rd")
        self.assertEqual(again.status_code, 400)
        message = again.get_json()["errors"]["phone"][0]
        self.assertIn("couldn't sign up this number", message)
        self.assertNotIn("already", message)  # don't confirm the number is enrolled

    def test_backup_phone_can_be_shared_but_not_equal_main(self):
        self.assertEqual(self.join_group(phone="250-555-0201", backupPhone="250-555-0299").status_code, 201)
        self.assertEqual(self.join_group(phone="250-555-0202", backupPhone="250-555-0299").status_code, 201)
        same = self.join_group(phone="250-555-0203", backupPhone="250 555 0203")
        self.assertIn("different number", same.get_json()["errors"]["backupPhone"][0])

    def test_join_places_household_on_map(self):
        with mock.patch("app.households.routes.geocode", return_value=KELOWNA) as geocode:
            self.join_group()
        geocode.assert_called_once_with("123 Maple St, Kelowna, BC")
        household = self.client.get(f"/api/groups/{self.group['id']}/households").get_json()["households"][0]
        self.assertAlmostEqual(household["lat"], KELOWNA[0])
        self.assertAlmostEqual(household["lng"], KELOWNA[1])

    def test_join_still_works_when_address_cant_be_placed(self):
        with mock.patch("app.households.routes.geocode", return_value=None):
            self.assertEqual(self.join_group().status_code, 201)
        household = self.client.get(f"/api/groups/{self.group['id']}/households").get_json()["households"][0]
        self.assertIsNone(household["lat"])


class CaptainHouseholdTests(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        self.signup()
        self.group = self.create_group()
        self.household_id = self.add_household(self.group["id"], needsNoVehicle=True, backupPhone="250-555-0299")
        self.url = f"/api/households/{self.household_id}"

    def test_list_shows_details_and_phones_sorted_by_address(self):
        self.add_household(self.group["id"], address="1 Apple Ave", phone="250-555-0201")
        data = self.client.get(f"/api/groups/{self.group['id']}/households").get_json()
        self.assertEqual(data["group"], {"id": self.group["id"], "name": "Maple Street", "role": "captain"})
        self.assertEqual([h["address"] for h in data["households"]], ["1 Apple Ave", "123 Maple St, Kelowna, BC"])
        maple = data["households"][1]
        self.assertEqual((maple["phone"], maple["backupPhone"]), ("+12505550200", "+12505550299"))
        self.assertTrue(maple["needsNoVehicle"] and maple["hasPriorityNeeds"])
        self.assertFalse(maple["optedOut"])

    def test_group_card_counts_households(self):
        self.assertEqual(self.client.get(f"/api/groups/{self.group['id']}").get_json()["group"]["householdCount"], 1)

    def test_view_one(self):
        self.assertEqual(self.client.get(self.url).get_json()["household"]["id"], self.household_id)

    def test_edit_details_and_regeocode_only_when_address_changes(self):
        with mock.patch("app.households.routes.geocode", return_value=KELOWNA) as geocode:
            same = self.client.put(self.url, json={"address": "123 Maple St, Kelowna, BC", "hasPets": True})
            geocode.assert_not_called()
            moved = self.client.put(self.url, json={"address": "5 New Rd, Kelowna", "notes": "Gate code 12"})
            geocode.assert_called_once_with("5 New Rd, Kelowna")
        self.assertTrue(same.get_json()["household"]["hasPets"])
        household = moved.get_json()["household"]
        self.assertEqual((household["address"], household["notes"]), ("5 New Rd, Kelowna", "Gate code 12"))
        self.assertFalse(household["hasPets"])  # needs are replaced, not merged
        self.assertAlmostEqual(household["lat"], KELOWNA[0])

    def test_edit_validates(self):
        response = self.client.put(self.url, json={"address": " ", "notes": "x" * 501})
        self.assertEqual(set(response.get_json()["errors"]), {"address", "notes"})

    def test_remove_deletes_household_and_its_phones(self):
        self.assertEqual(self.client.delete(self.url).status_code, 204)
        self.assertEqual(self.client.get(self.url).status_code, 404)
        with self.app.app_context():
            self.assertEqual(db.session.scalar(select(func.count(Contact.id))), 0)

    def test_cant_remove_during_a_check_in(self):
        with self.app.app_context():
            db.session.add(Event(group_id=self.group["id"]))
            db.session.commit()
        response = self.client.delete(self.url)
        self.assertEqual(response.status_code, 409)
        self.assertIn("All clear", response.get_json()["error"])
