import csv
import unittest
from datetime import datetime, timedelta, timezone
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from simulation import WildfireSimulation
from simulation.plot_wildfire import (
    cell_vertices,
    find_perimeters,
    fire_points_in_bbox,
    main,
    perimeter_rings_km,
)
from simulation.wildfire_simulation import simulate_spread


class SpreadTests(unittest.TestCase):
    def test_default_frame_spacing_and_neighbor_arrivals(self):
        frames = dict(simulate_spread())

        self.assertEqual(list(frames), [i / 4 for i in range(49)])
        self.assertEqual(frames[0], {(0, 0)})
        self.assertEqual(frames[0.25], {(0, 0)})
        self.assertEqual(frames[0.5], {(0, 0), (-1, 0), (1, 0), (0, -1), (0, 1)})
        self.assertEqual(frames[0.75], {(x, y) for x in (-1, 0, 1) for y in (-1, 0, 1)})

    def test_zero_spread_speed_reaches_only_ignition_cell(self):
        frames = list(simulate_spread(hours=1, step_minutes=30, speed_m_per_hour=0))

        self.assertEqual(frames, [(0.0, {(0, 0)}), (0.5, {(0, 0)}), (1.0, {(0, 0)})])

    def test_invalid_grid_step_is_rejected(self):
        with self.assertRaises(ValueError):
            list(simulate_spread(step_minutes=0))


class TargetArrivalTests(unittest.TestCase):
    timestamp = datetime(2024, 7, 19, 18, 18, 40, tzinfo=timezone.utc)

    def test_arrival_is_precise_between_animation_frames(self):
        simulation = WildfireSimulation([(0, 0)], self.timestamp, (0.0009, 0.0009))

        result = simulation.run()

        self.assertAlmostEqual((result.estimated_arrival - self.timestamp).total_seconds(), 2545.5844, places=3)
        frames = dict(result.frames)
        self.assertNotIn((1, 1), frames[0.5])
        self.assertIn((1, 1), frames[0.75])

    def test_earliest_path_can_start_at_the_second_ignition(self):
        simulation = WildfireSimulation(
            [(0, 0), (0.0036, 0)], self.timestamp, (0.0027, 0), hours=1
        )

        result = simulation.run()

        self.assertEqual(result.frames[0], (0, {(0, 0), (4, 0)}))
        self.assertEqual(result.estimated_arrival, self.timestamp + timedelta(minutes=30))

    def test_target_outside_the_time_horizon_has_no_arrival(self):
        simulation = WildfireSimulation([(0, 0)], self.timestamp, (0.0045, 0), hours=1)

        self.assertIsNone(simulation.run().estimated_arrival)

    def test_partial_final_frame_includes_arrival_at_the_horizon(self):
        simulation = WildfireSimulation(
            [(0, 0)], self.timestamp, (0.0018, 0), hours=1, step_minutes=40
        )

        result = simulation.run()

        self.assertEqual(result.frames[-1][0], 1)
        self.assertEqual(result.estimated_arrival, self.timestamp + timedelta(hours=1))

    def test_requires_a_fire_point(self):
        with self.assertRaisesRegex(ValueError, "At least one ignition"):
            WildfireSimulation([], self.timestamp, (0, 0)).run()

    def test_second_site_starts_at_its_recorded_time(self):
        later = self.timestamp + timedelta(minutes=35)
        simulation = WildfireSimulation(
            [(0, 0), (0.0036, 0)],
            self.timestamp,
            (0.0036, 0),
            hours=1,
            speed_m_per_hour=0,
            ignition_times=[self.timestamp, later],
        )

        result = simulation.run()

        frames = dict(result.frames)
        self.assertEqual(frames[0.5], {(0, 0)})
        self.assertEqual(frames[0.75], {(0, 0), (4, 0)})
        self.assertEqual(result.estimated_arrival, later)

    def test_invalid_ignition_schedule_is_rejected(self):
        for times in ([], [self.timestamp - timedelta(minutes=1)]):
            with self.subTest(times=times), self.assertRaises(ValueError):
                WildfireSimulation([(0, 0)], self.timestamp, (0, 0), ignition_times=times).run()


class FireDatasetTests(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(TemporaryDirectory()))
        path = self.directory / "BC Fire Perimeters 2022-2024.csv"
        with path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(
                ["FIRE_YEAR", "FIRE_NUMBER", "FIRE_SIZE_HECTARES", "geometry_wkt"]
            )
            writer.writerow(["2023", "Q001", "8.1", "0 0 0, " * 20_000])
            writer.writerow([
                "2024", "Q001", "9.2",
                "MULTIPOLYGON Z (((-121.5 52.5 0, -121.2 52.5 0, -121.2 52.8 0, -121.5 52.5 0)))",
            ])
        path = self.directory / "BC Fire Points 2022-2024.csv"
        with path.open("w", encoding="utf-8", newline="") as stream:
            csv.writer(stream).writerows(
                [
                    ["WILDFIRE_YEAR", "Fire Number", "LONGITUDE", "LATITUDE", "IGNITION DATE"],
                    ["2024", "Q001", -121.5, 52.5, "2024-07-19 6:18:40 PM"],
                    ["2023", "Q001", -122, 52, "2023-07-07 4:00:00 PM"],
                    ["2024", "Q002", -121, 52.5, "2024-07-19"],
                    ["2024", "Q003", -121.5, 53, "2024-07-19"],
                ]
            )

    def test_bbox_keeps_west_and_south_edges_and_excludes_east_and_north(self):
        points = fire_points_in_bbox(self.directory, (-122, 52, -121, 53))

        self.assertEqual(
            points,
            {
                ("2024", "Q001"): ((-121.5, 52.5), "2024-07-19 6:18:40 PM"),
                ("2023", "Q001"): ((-122.0, 52.0), "2023-07-07 4:00:00 PM"),
            },
        )

    def test_bbox_with_reversed_bounds_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "BBox must be ordered"):
            fire_points_in_bbox(self.directory, (-121, 52, -122, 53))

    def test_finds_matching_year_and_fire_number_after_large_csv_field(self):
        perimeters = find_perimeters(self.directory, [("2023", "Q001"), ("2024", "Q001")])

        self.assertEqual(
            {key: row["FIRE_SIZE_HECTARES"] for key, row in perimeters.items()},
            {("2023", "Q001"): "8.1", ("2024", "Q001"): "9.2"},
        )

    def test_does_not_match_fire_number_in_wrong_year(self):
        self.assertEqual(find_perimeters(self.directory, [("2022", "Q001")]), {})

    @unittest.skipUnless(find_spec("matplotlib"), "Matplotlib is needed for the plot.")
    def test_plot_counts_ignition_sites_as_the_minute_slider_advances(self):
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from matplotlib.widgets import Slider

        sliders = []

        def capture_slider(*args, **kwargs):
            slider = Slider(*args, **kwargs)
            sliders.append(slider)
            return slider

        path = self.directory / "BC Fire Points 2022-2024.csv"
        with path.open("a", encoding="utf-8", newline="") as stream:
            csv.writer(stream).writerow(["2024", "Q004", -121.51, 52.51, "2024-07-19 6:48:40 PM"])

        self.addCleanup(plt.close, "all")
        with (
            patch("simulation.plot_wildfire.CSV_DIRECTORY", self.directory),
            patch("sys.argv", ["plot_wildfire", "--fire-number", "Q001", "--fire-number", "Q004"]),
            patch("matplotlib.widgets.Slider", side_effect=capture_slider),
            patch.object(FigureCanvasAgg, "draw"),
            patch.object(plt, "show"),
        ):
            main()
            map_axis, area_axis, notes_axis, *_ = plt.gcf().axes
            self.assertLess(map_axis.get_ylim()[1], 5)
            self.assertGreater(max(map_axis.lines[0].get_ydata()), 20)
            self.assertEqual(list(area_axis.lines[0].get_xdata()), list(range(721)))
            self.assertFalse(area_axis.texts)
            notes = notes_axis.tables[0]
            self.assertEqual(notes[1, 1].get_text().get_text(), "1 / 2")
            self.assertEqual(notes[3, 1].get_text().get_text(), "300 min left")
            self.assertEqual(notes[4, 1].get_text().get_text(), "1 / 2")
            sliders[0].set_val(29)
            self.assertEqual(len(map_axis.collections[1].get_offsets()), 1)
            sliders[0].set_val(30)
            self.assertEqual(len(map_axis.collections[1].get_offsets()), 2)
            self.assertEqual(notes[4, 1].get_text().get_text(), "2 / 2")
            sliders[0].set_val(300)
            self.assertEqual(notes[3, 1].get_text().get_text(), "Reached")


class MapGeometryTests(unittest.TestCase):
    def test_perimeter_projection_keeps_separate_polygons_and_holes(self):
        wkt = (
            "MULTIPOLYGON Z (((0 0 0, 1 0 0, 1 1 0, 0 0 0), "
            "(0.5 0.2 0, 0.6 0.2 0, 0.6 0.3 0, 0.5 0.2 0)), "
            "((2 2 0, 2 3 0, 3 3 0, 2 2 0)))"
        )
        rings = list(perimeter_rings_km(wkt, (0, 0)))

        self.assertEqual([len(ring) for ring in rings], [4, 4, 4])
        self.assertEqual(rings[0][0], (0, 0))
        self.assertAlmostEqual(rings[0][1][0], 111.195, places=3)
        self.assertEqual(rings[0][1][1], 0)

    def test_grid_cell_is_drawn_at_its_true_size(self):
        self.assertEqual(
            cell_vertices({(0, 0)}, 0.1),
            [[(-0.05, -0.05), (0.05, -0.05), (0.05, 0.05), (-0.05, 0.05)]],
        )
