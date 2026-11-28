import csv
import unittest
from datetime import datetime, timedelta
from math import nextafter
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from simulation.ignition_counts import (
    HourlyIgnitionModel,
    negative_binomial_quantile,
    random_ignitions,
)


class RandomIgnitionTests(unittest.TestCase):
    def test_fixed_count_draws_distinct_sites_and_reproducible_start_minutes(self):
        timestamp = datetime(2026, 7, 18, 16)
        locations = [(0, 0), (1, 1), (1, 1), (2, 2)]

        records = random_ignitions(locations, 2, timestamp, Random(42))

        self.assertEqual(len({point for _, point in records}), 2)
        self.assertTrue(all(timestamp <= time < timestamp + timedelta(hours=1) for time, _ in records))
        self.assertEqual(records, random_ignitions(reversed(locations), 2, timestamp, Random(42)))
        self.assertNotEqual(records, random_ignitions(locations, 2, timestamp, Random(7)))

    def test_impossible_count_is_not_silently_capped(self):
        timestamp = datetime(2026, 7, 18, 16)
        with self.assertRaisesRegex(ValueError, "Only 1 distinct"):
            random_ignitions([(0, 0), (0, 0)], 2, timestamp, Random(42))

    def test_requested_count_must_be_a_positive_integer(self):
        for count in (0, -1, 1.5, True):
            with self.subTest(count=count), self.assertRaisesRegex(ValueError, "positive integer"):
                random_ignitions([(0, 0)], count, datetime(2026, 7, 18, 16), Random(42))

    def test_provided_coordinates_are_kept_while_missing_sites_are_filled(self):
        timestamp = datetime(2026, 7, 18, 16)
        provided = [(-122, 52), (-121.5, 52.4)]
        records = random_ignitions(
            [(0, 0), (-122, 52)], 3, timestamp, Random(42), specified=provided
        )

        self.assertEqual({point for _, point in records}, {*provided, (0, 0)})
        with self.assertRaisesRegex(ValueError, "More coordinates than fire points"):
            random_ignitions([], 1, timestamp, Random(42), specified=provided)


class QuantileTests(unittest.TestCase):
    def test_geometric_special_case_matches_cdf_boundaries(self):
        for u, expected in ((0, 0), (0.5, 0), (0.50001, 1), (0.75, 1), (0.875, 2)):
            with self.subTest(u=u):
                self.assertEqual(negative_binomial_quantile(u, mean=1, size=1), expected)

    def test_sample_near_one_is_not_clipped(self):
        self.assertEqual(negative_binomial_quantile(nextafter(1, 0), mean=1, size=1), 52)

    def test_one_and_out_of_range_draws_are_rejected(self):
        for u in (-0.01, 1, 1.01, float("nan")):
            with self.subTest(u=u), self.assertRaises(ValueError):
                negative_binomial_quantile(u, mean=1, size=1)

    def test_zero_mean_always_returns_zero(self):
        self.assertEqual(negative_binomial_quantile(0.99, mean=0, size=1), 0)

    def test_invalid_parameters_are_rejected(self):
        for mean, size in ((-1, 1), (1, 0), (float("inf"), 1), (1, float("nan"))):
            with self.subTest(mean=mean, size=size), self.assertRaises(ValueError):
                negative_binomial_quantile(0.5, mean, size)


class HourlyIgnitionTests(unittest.TestCase):
    def test_sample_uses_the_selected_slot_and_one_seeded_uniform_draw(self):
        model = HourlyIgnitionModel(means={(7, 16): 1, (7, 17): 0}, size=1)
        rng = Random(7)

        self.assertEqual([model.sample(7, 16, rng=rng) for _ in range(6)], [0, 0, 1, 0, 1, 0])
        self.assertEqual(model.sample(7, 17, rng=rng), 0)

    def test_fit_counts_zero_hours_and_excludes_untimed_and_holdout_rows(self):
        directory = Path(self.enterContext(TemporaryDirectory()))
        with (directory / "BC Fire Points sample.csv").open("w", newline="", encoding="utf-8") as stream:
            csv.writer(stream).writerows(
                [
                    ["IGNITION DATE"],
                    ["2022-05-02 4:15:00 PM"],
                    ["2022-05-03"],
                    ["2025-05-02 4:15:00 PM"],
                ]
            )

        model = HourlyIgnitionModel.fit(directory, training_years=(2022,))

        self.assertEqual(len(model.means), 120)
        self.assertAlmostEqual(model.means[5, 16], 1.5 / 32)
        self.assertAlmostEqual(model.means[5, 17], 0.5 / 32)
        self.assertGreater(model.size, 0)

    def test_fit_requires_at_least_one_timed_start(self):
        directory = Path(self.enterContext(TemporaryDirectory()))

        with self.assertRaisesRegex(ValueError, "No fire starts with usable times"):
            HourlyIgnitionModel.fit(directory)
