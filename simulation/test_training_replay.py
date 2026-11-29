import unittest

from simulation.training_replay import training_replay


class TrainingReplayTests(unittest.TestCase):
    start = [-121.443, 52.923]

    def test_uses_provided_points_and_exports_timed_geographic_geometry(self):
        destination = [-121.429, 52.923]
        replay = training_replay({"start": self.start, "destination": destination})

        self.assertEqual(replay["start"], tuple(self.start))
        self.assertEqual(replay["destination"], tuple(destination))
        self.assertEqual(len(replay["ignitions"]), 3)
        self.assertEqual(replay["durationMinutes"], 360)
        self.assertEqual(replay["route"]["type"], "LineString")
        self.assertGreater(replay["travelMinutes"], 0)
        for expected, actual in zip(
            [self.start, destination], [replay["route"]["coordinates"][0], replay["route"]["coordinates"][-1]]
        ):
            for supplied, grid_center in zip(expected, actual):
                self.assertAlmostEqual(supplied, grid_center, delta=0.001)
        cells = replay["fireCells"]
        self.assertEqual(sum(cell["arrivalMinute"] == 0 for cell in cells), 1)
        self.assertTrue(any(40 < cell["arrivalMinute"] <= 360 for cell in cells))
        ring = cells[0]["geometry"]["coordinates"][0]
        self.assertEqual(len(ring), 5)
        self.assertEqual(ring[0], ring[-1])

    def test_does_not_turn_a_burning_destination_into_a_route(self):
        replay = training_replay({"start": self.start, "destination": [-121.455, 52.9275]})

        self.assertIsNone(replay["route"])
        self.assertIsNone(replay["travelMinutes"])
        self.assertTrue(replay["fireCells"])

    def test_rejects_missing_location_reversed_coordinates_and_out_of_scope_spots(self):
        destination = [-121.429, 52.923]
        for payload, message in (
            ({"destination": destination}, "Starting location"),
            ({"start": self.start, "destination": destination[::-1]}, "Designated evacuation spot"),
            ({"start": [False, 52.923], "destination": destination}, "Starting location"),
            ({"start": self.start, "destination": [-121, 53]}, "within 10 km"),
            ({"start": self.start, "destination": self.start}, "farther"),
        ):
            with self.subTest(payload=payload), self.assertRaisesRegex(ValueError, message):
                training_replay(payload)
