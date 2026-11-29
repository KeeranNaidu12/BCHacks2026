import unittest
from dataclasses import replace
from datetime import datetime
from math import sqrt

from simulation import EvacuationPlanner, WildfireSimulation


class EvacuationPlannerTests(unittest.TestCase):
    def setUp(self):
        self.wildfire = WildfireSimulation(
            [(0, 0)], datetime(2026, 7, 18, 16), (0.0009, 0),
            hours=2, cell_size_m=100, speed_m_per_hour=200,
        )
        self.destinations = [(0.0009, 0), (0.0018, 0)]

    def test_plan_returns_continuous_relocation_legs_with_stable_destination_indices(self):
        planner = EvacuationPlanner(self.wildfire, self.destinations, wait_minutes=10, seed=42)
        self.destinations.reverse()

        first, relocation, stranded = planner.plan(departure_minute=10, spread=self.wildfire.run())

        self.assertEqual(planner.destinations, ((0.0009, 0), (0.0018, 0)))
        self.assertEqual(planner.destination_cells, ((1, 0), (2, 0)))
        self.assertEqual((first.minute, first.destination_index), (10, 0))
        self.assertAlmostEqual(relocation.minute, 28.25)
        self.assertEqual((relocation.previous_destination_index, relocation.destination_index), (0, 1))
        self.assertEqual(relocation.route.cells, ((1, 0), (2, 0)))
        self.assertEqual(relocation.origin, first.route.cells[-1])
        self.assertAlmostEqual(stranded.minute, 58.25)
        self.assertEqual(stranded.origin, (2, 0))
        self.assertIsNone(stranded.route)
        self.assertIsNone(stranded.destination_index)
        self.assertTrue(stranded.no_unused_destinations)

    def test_probability_scores_remain_aligned_with_original_destination_list(self):
        planner = EvacuationPlanner(
            self.wildfire, self.destinations, wait_minutes=10, probability_trials=17, seed=42,
        )

        first, relocation, stranded = planner.plan()

        self.assertEqual(first.destination_index, 0)
        self.assertEqual([score.route_passes for score in first.scores], [17, 17])
        self.assertEqual(relocation.destination_index, 1)
        self.assertIsNone(relocation.scores[0])
        self.assertEqual(relocation.scores[1].trials, 17)
        self.assertGreater(relocation.scores[1].route_passes, 0)
        self.assertEqual(stranded.scores, (None, None))

    def test_departure_after_fire_reaches_start_returns_no_route(self):
        leg, = EvacuationPlanner(self.wildfire, self.destinations).plan(departure_minute=30)

        self.assertEqual((leg.minute, leg.origin), (30, (1, 0)))
        self.assertIsNone(leg.route)
        self.assertIsNone(leg.destination_index)
        self.assertFalse(leg.no_unused_destinations)

    def test_rejects_empty_or_same_cell_destinations(self):
        with self.assertRaisesRegex(ValueError, "At least one training destination"):
            EvacuationPlanner(self.wildfire, [])
        with self.assertRaisesRegex(ValueError, "distinct grid cells"):
            EvacuationPlanner(self.wildfire, [(0.0009, 0), (0.00091, 0)])

    def test_reports_distance_along_a_diagonal_and_travel_time_at_car_speed(self):
        wildfire = replace(self.wildfire, speed_m_per_hour=0)
        planner = EvacuationPlanner(wildfire, [(0.0018, 0.0009)], travel_speed_m_per_hour=40000, seed=42)

        leg, = planner.plan(packing_minutes=12)

        self.assertEqual(leg.route.cells, ((1, 0), (2, 1)))
        self.assertAlmostEqual(leg.distance_km, sqrt(2) / 10)
        self.assertAlmostEqual(leg.route.travel_minutes, 60 * (sqrt(2) / 10) / 40)
        self.assertEqual((leg.minute, leg.packing_minutes, leg.requested_packing_minutes), (12, 12, 12))

    def test_caps_packing_when_fire_approaches_the_starting_cell(self):
        planner = EvacuationPlanner(self.wildfire, [self.destinations[1]], wait_minutes=10, seed=42)

        first = planner.plan(packing_minutes=40)[0]

        self.assertAlmostEqual(first.packing_minutes, 27.5)
        self.assertAlmostEqual(first.minute, 27.5)
        self.assertEqual(first.requested_packing_minutes, 40)
        self.assertAlmostEqual(first.route.minimum_buffer_minutes, planner.warning_minutes)

    def test_skips_packing_if_the_same_wind_trials_show_a_drop_in_clearance(self):
        planner = EvacuationPlanner(
            self.wildfire, [self.destinations[1]], probability_trials=17, wait_minutes=10, seed=42,
        )
        delayed = planner.plan(departure_minute=25)[0]
        first = planner.plan(packing_minutes=25)[0]

        self.assertEqual(first.selected_score.route_passes, 17)
        self.assertLess(delayed.selected_score.route_passes, 17)
        self.assertEqual((first.minute, first.packing_minutes, first.requested_packing_minutes), (0, 0, 25))

    def test_invalid_packing_time_is_rejected(self):
        planner = EvacuationPlanner(self.wildfire, self.destinations)
        for invalid in (-1, float("inf"), float("nan")):
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, "Packing time"):
                planner.plan(packing_minutes=invalid)
