"""Address to map point, with the BC Address Geocoder's responses faked (no network)."""
import unittest
from unittest import mock

from flask import Flask

from app import geocode as geocode_module
from app.geocode import geocode


def bc_response(score=100, precision="CIVIC_NUMBER", coordinates=(-119.4960, 49.8880)):
    return {"features": [{
        "geometry": {"coordinates": list(coordinates)},
        "properties": {"score": score, "matchPrecision": precision},
    }]}


class GeocodeTests(unittest.TestCase):
    def setUp(self):
        app = Flask(__name__)
        app.config["GEOCODER"] = "bc"
        context = app.app_context()
        context.push()
        self.addCleanup(context.pop)
        self.app = app

    def fake(self, response=None, error=None):
        return mock.patch.object(geocode_module, "_fetch_bc", return_value=response, side_effect=error)

    def test_precise_match_returns_lat_lng(self):
        with self.fake(bc_response()) as fetch:
            self.assertEqual(geocode("123 Maple St, Kelowna"), (49.8880, -119.4960))
        fetch.assert_called_once_with("123 Maple St, Kelowna")

    def test_block_level_match_is_accepted(self):
        with self.fake(bc_response(precision="BLOCK", score=85)):
            self.assertIsNotNone(geocode("100 block Maple St"))

    def test_vague_or_low_confidence_matches_are_rejected(self):
        for precision, score in (("STREET", 95), ("LOCALITY", 90), ("PROVINCE", 1), ("CIVIC_NUMBER", 60)):
            with self.subTest(precision=precision, score=score), self.fake(bc_response(score, precision)):
                self.assertIsNone(geocode("somewhere"))

    def test_no_results(self):
        with self.fake({"features": []}):
            self.assertIsNone(geocode("nowhere"))

    def test_network_errors_never_break_sign_up(self):
        with self.fake(error=TimeoutError("slow")), self.assertLogs("app.geocode", "WARNING"):
            self.assertIsNone(geocode("123 Maple St"))

    def test_turned_off_or_blank_address_makes_no_request(self):
        with self.fake(bc_response()) as fetch:
            self.assertIsNone(geocode("   "))
            self.app.config["GEOCODER"] = "none"
            self.assertIsNone(geocode("123 Maple St"))
        fetch.assert_not_called()

    def test_unknown_setting_is_a_clear_error(self):
        self.app.config["GEOCODER"] = "google"
        with self.assertRaises(ValueError):
            geocode("123 Maple St")
