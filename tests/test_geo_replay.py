"""Offline structure checks; live PostGIS integration must be tested separately."""
from pathlib import Path
import runpy
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
normalize = runpy.run_path(str(ROOT / "app" / "geo.py"))["normalize_polygon"]
scenario = runpy.run_path(str(ROOT / "scripts" / "replay.py"))["scenario"]


class TestGeoReplay(unittest.TestCase):
    def test_polygon_to_multi(self):
        ring = [[-119,49],[-118,49],[-118,50],[-119,49]]
        self.assertEqual(normalize({"type":"Polygon","coordinates":[ring]}),
                         {"type":"MultiPolygon","coordinates":[[ring]]})

    def test_feature_and_altitude(self):
        ring = [[-119,49,0],[-118,49,1],[-118,50,2],[-119,49,0]]
        result = normalize({"type":"Feature","geometry":{"type":"Polygon","coordinates":[ring]}})
        self.assertEqual(result["coordinates"][0][0][1], [-118,49])

    def test_reject_non_polygon_and_open_ring(self):
        for obj in ({"type":"Point","coordinates":[0,0]},
                    {"type":"Polygon","coordinates":[[[0,0],[1,0],[1,1],[0,1]]]}):
            with self.assertRaises(ValueError):
                normalize(obj)

    def test_historical_reference_and_synthetic_boundary(self):
        data = scenario()
        self.assertEqual(data["fire_number"], "K52767")
        self.assertEqual(data["recorded_perimeter_hectares"], 13970.4)
        self.assertEqual(normalize(data["training_boundary"])["type"], "MultiPolygon")
        self.assertIn("Synthetic", data["boundary_note"])


if __name__ == "__main__":
    unittest.main()
