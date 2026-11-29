import unittest
from datetime import datetime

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
