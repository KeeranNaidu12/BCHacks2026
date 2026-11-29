import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

from simulation import SpreadResult
from simulation.destination_trials import assess_destinations, score_routes
from simulation.entities import EvacuationSimulation
from simulation.mcts import RoutePlan


class DestinationTrialTests(unittest.TestCase):
    def spread(self, arrivals, hours=4):
        return SpreadResult(((hours, frozenset(arrivals)),), (), 100, arrivals)

    def test_destination_only_and_full_route_use_the_same_trials(self):
        east = RoutePlan(((0, 0), (1, 0), (2, 0)), (0, 1, 2), 60)
        north = RoutePlan(((0, 0), (0, 1), (0, 2)), (0, 1, 2), 60)
        trials = [
            self.spread({(1, 0): 0.9}),
            self.spread({(1, 0): 1.5, (0, 2): 3}),
            self.spread({(2, 0): 3.1}),
        ]

        first, second, missing = score_routes((east, north, None), trials, wait_minutes=60)

        self.assertEqual((first.destination_passes, first.route_passes, first.trials), (3, 1, 3))
        self.assertEqual((second.destination_passes, second.route_passes, second.trials), (2, 2, 3))
        self.assertIsNone(missing)

    def test_diagonal_route_fails_when_fire_reaches_a_corner_at_crossing_time(self):
        diagonal = RoutePlan(((0, 0), (1, 1)), (0, 2), 60)
        trials = [self.spread({(1, 0): 1}), self.spread({(0, 1): 1.1})]

        score, = score_routes((diagonal,), trials, wait_minutes=0)

        self.assertEqual((score.destination_passes, score.route_passes), (2, 1))

    def test_arrival_at_run_end_can_be_checked_but_a_wait_past_it_cannot(self):
        route = RoutePlan(((0, 0), (1, 0)), (0, 1), 60)
        trial = self.spread({}, hours=1)

        score, = score_routes((route,), [trial], wait_minutes=0)
        self.assertEqual(score.route_passes, 1)
        with self.assertRaisesRegex(ValueError, "Trial ends before"):
            score_routes((route,), [trial], wait_minutes=1)

    def test_scores_a_reference_route_even_if_its_wait_failed_in_the_reference(self):
        timestamp = datetime(2026, 7, 18, 16)
        simulation = EvacuationSimulation(
            [(0, 0)], timestamp, (0, 0), safe_zone=(0.0009, 0),
            ignition_times=(timestamp + timedelta(hours=4),), cell_size_m=100,
        )
        reference = self.spread({(1, 0): 1.5})

        scores = assess_destinations(
            simulation, reference, trials=3, departure_hours=0, travel_speed_m_per_hour=100,
            wait_minutes=60, speed_range=(150, 250), seed=42,
        )

        score, = scores
        self.assertIsNotNone(score)
        self.assertEqual(score.route.cells, ((0, 0), (1, 0)))
        self.assertEqual((score.destination_passes, score.route_passes, score.trials), (3, 3, 3))

        strict_scores = assess_destinations(
            simulation, reference, trials=3, departure_hours=0, travel_speed_m_per_hour=100,
            wait_minutes=60, speed_range=(150, 250), seed=42, require_reference_wait=True,
        )
        self.assertEqual(strict_scores, (None,))

    def test_no_score_when_wait_would_extend_past_reference_horizon(self):
        timestamp = datetime(2026, 7, 18, 16)
        simulation = EvacuationSimulation(
            [(0, 0)], timestamp, (0, 0), safe_zone=(0.0009, 0), cell_size_m=100,
        )
        scores = assess_destinations(
            simulation, self.spread({}, hours=1.5), trials=3, departure_hours=0,
            travel_speed_m_per_hour=100, wait_minutes=60, speed_range=None, seed=42,
        )
        self.assertEqual(scores, (None,))

    def test_parallel_workers_preserve_seeded_scores_with_uneven_batches(self):
        timestamp = datetime(2026, 7, 18, 16)
        simulation = EvacuationSimulation(
            [(0, 0)], timestamp, (0.0009, 0), cell_size_m=100,
            safe_zones=((0.0018, 0), (0.0009, 0.0009), (0.09, 0)),
        )
        inputs = dict(
            trials=17, departure_hours=0.4, travel_speed_m_per_hour=4000,
            wait_minutes=8, speed_range=(150, 250), seed=42, iterations=60,
        )
        reference = self.spread({})
        serial = assess_destinations(simulation, reference, **inputs)
        with patch("simulation.destination_trials.os.cpu_count", return_value=3):
            parallel = assess_destinations(simulation, reference, workers=3, **inputs)

        self.assertEqual(parallel, serial)
        self.assertIsNone(parallel[2])
        for score in parallel[:2]:
            self.assertEqual(score.trials, 17)
            self.assertTrue(0 < score.route_passes < 17)

    def test_invalid_probability_worker_count_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Probability workers"):
            assess_destinations(
                None, None, trials=1, departure_hours=0, travel_speed_m_per_hour=4000,
                wait_minutes=0, speed_range=None, seed=42, workers=0,
            )
