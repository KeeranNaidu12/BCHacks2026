import csv
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from analysis.plot_wildfire import recorded_area
from analysis.wildfire_simulation import simulate_spread


class SpreadTests(unittest.TestCase):
    def test_default_frame_spacing_and_areas(self):
        frames = list(simulate_spread())

        self.assertEqual([hour for hour, _ in frames], [i / 4 for i in range(49)])
        self.assertEqual(frames[0], (0.0, 0.0))
        self.assertAlmostEqual(frames[4][1], 12.5664, places=4)
        self.assertAlmostEqual(frames[-1][1], 1809.5574, places=4)

    def test_zero_spread_speed_leaves_area_at_zero(self):
        frames = list(simulate_spread(hours=1, step_minutes=30, speed_m_per_hour=0))

        self.assertEqual(frames, [(0.0, 0.0), (0.5, 0.0), (1.0, 0.0)])


class RecordedAreaTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.path = Path(directory) / "perimeters.csv"
        with self.path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(
                ["FIRE_YEAR", "FIRE_NUMBER", "FIRE_SIZE_HECTARES", "geometry_wkt"]
            )
            writer.writerow(["2023", "Q001", "8.1", "0 0 0, " * 20_000])
            writer.writerow(["2024", "Q001", "9.2", "0 0 0, 1 1 0"])

    def test_finds_matching_year_and_fire_number_after_large_csv_field(self):
        self.assertEqual(recorded_area(self.path, "2024", "Q001"), 9.2)

    def test_does_not_match_fire_number_in_wrong_year(self):
        with self.assertRaisesRegex(ValueError, "No perimeter found"):
            recorded_area(self.path, "2022", "Q001")
