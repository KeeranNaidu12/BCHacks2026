import csv
import unittest
from datetime import datetime, timedelta, timezone
from importlib.util import find_spec
from io import StringIO
from math import sqrt
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from simulation import WildfireSimulation, WindEffect
from simulation.plot_wildfire import (
    ask_destination,
    cell_outline_segments,
    cell_vertices,
    find_perimeters,
    fire_points_in_bbox,
    first_arrival_site,
    main,
    perimeter_rings_km,
)
from simulation.wildfire_simulation import grid_directions, simulate_spread


class SpreadTests(unittest.TestCase):
    def test_grid_radius_adds_unique_headings_without_repeating_straight_moves(self):
        for radius, expected in ((1, 8), (2, 16), (3, 32)):
            with self.subTest(radius=radius):
                self.assertEqual(len(grid_directions(radius)), expected)

        directions = grid_directions(2)
        self.assertIn((2, 1), directions)
        self.assertNotIn((2, 2), directions)
        self.assertNotIn((0, 0), directions)

    def test_grid_radius_must_be_a_positive_integer(self):
        for radius in (0, -1, 1.5, True):
            with self.subTest(radius=radius), self.assertRaisesRegex(ValueError, "Neighbour radius"):
                grid_directions(radius)

    def test_extra_heading_updates_both_the_footprint_and_the_eta(self):
        timestamp = datetime(2024, 7, 19, 18)
        args = ([(0, 0)], timestamp, (0.0018, 0.0009))
        settings = dict(hours=2.25, speed_m_per_hour=100, cell_size_m=100)

        adjacent_only = WildfireSimulation(*args, **settings, neighbor_radius_cells=1).run()
        extended = WildfireSimulation(*args, **settings, neighbor_radius_cells=2).run()

        self.assertIsNone(adjacent_only.estimated_arrival)
        self.assertNotIn((2, 1), adjacent_only.frames[-1][1])
        self.assertEqual(extended.estimated_arrival, timestamp + timedelta(hours=sqrt(5)))
        self.assertIn((2, 1), extended.frames[-1][1])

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

    def test_result_returns_total_and_area_by_hour_without_counting_overlap_twice(self):
        timestamp = datetime(2024, 7, 19, 18)
        result = WildfireSimulation(
            [(0, 0), (0.0001, 0), (0.0009, 0)],
            timestamp, (0.01, 0), hours=1, step_minutes=30, cell_size_m=50,
            speed_m_per_hour=0,
            ignition_times=[timestamp, timestamp, timestamp + timedelta(minutes=30)],
        ).run()

        self.assertEqual(result.cell_size_m, 50)
        self.assertEqual(result.burned_area_ha_by_hour, ((0.0, 0.25), (0.5, 0.5), (1.0, 0.5)))
        self.assertEqual(result.total_burned_area_ha, 0.5)

    def test_result_returns_zero_area_if_no_fire_started_in_the_window(self):
        timestamp = datetime(2024, 7, 19, 18)
        result = WildfireSimulation(
            [(0, 0)], timestamp, (0.01, 0), hours=1,
            ignition_times=[timestamp + timedelta(hours=2)],
        ).run()

        self.assertEqual(result.total_burned_area_ha, 0)
        self.assertTrue(all(area == 0 for _, area in result.burned_area_ha_by_hour))


class WindEffectTests(unittest.TestCase):
    timestamp = datetime(2024, 7, 19, 18, 18, 40, tzinfo=timezone.utc)

    def test_east_wind_adjusts_cardinal_and_diagonal_spread(self):
        wind = WindEffect(toward_degrees=90)

        for step, expected in (((1, 0), 300), ((0, 1), 150), ((-1, 0), 100), ((1, 1), 256.066)):
            with self.subTest(step=step):
                self.assertAlmostEqual(150 * wind.multiplier(*step), expected, places=3)

    def test_wind_rejects_invalid_bearing_and_factors(self):
        for args in ((-1,), (360,), (90, 0.9), (90, 2, 0), (90, 2, 1.1)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                WindEffect(*args)
        with self.assertRaisesRegex(ValueError, "must have a direction"):
            WindEffect(0).multiplier(0, 0)

    def test_eta_and_footprint_agree_and_upwind_fire_reaches_later(self):
        result = WildfireSimulation(
            [(0, 0), (0.0036, 0)], self.timestamp, (0.0018, 0),
            hours=2, step_minutes=10, speed_m_per_hour=150,
            wind=WindEffect(toward_degrees=90),
        ).run()

        self.assertEqual(
            result.estimated_arrivals,
            (self.timestamp + timedelta(minutes=40), self.timestamp + timedelta(hours=2)),
        )
        frames = dict(result.frames)
        self.assertNotIn((2, 0), frames[0.5])
        self.assertIn((2, 0), frames[2 / 3])

    def test_strength_factors_of_one_match_no_wind(self):
        args = ([(0, 0)], self.timestamp, (0.0018, 0))
        calm = WildfireSimulation(*args, hours=1.5).run()

        for neutral in (WindEffect(35, 1, 1), WindEffect.from_speed(35, 0)):
            with self.subTest(neutral=neutral):
                self.assertEqual(WildfireSimulation(*args, hours=1.5, wind=neutral).run(), calm)

    def test_steadier_wind_speed_increases_the_directional_effect(self):
        slower = WindEffect.from_speed(90, 20)
        faster = WindEffect.from_speed(90, 40)

        self.assertAlmostEqual(150 * slower.multiplier(1, 0), 300)
        self.assertAlmostEqual(150 * slower.multiplier(-1, 0), 100)
        self.assertGreater(faster.multiplier(1, 0), slower.multiplier(1, 0))
        self.assertLess(faster.multiplier(-1, 0), slower.multiplier(-1, 0))
        self.assertAlmostEqual(faster.multiplier(0, 1), 1)

    def test_wind_speed_must_be_finite_and_nonnegative(self):
        for speed in (-1, float("inf"), float("nan")):
            with self.subTest(speed=speed), self.assertRaisesRegex(ValueError, "Wind speed"):
                WindEffect.from_speed(90, speed)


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

    def test_later_faster_front_can_overtake_slow_front_without_double_counting(self):
        simulation = WildfireSimulation(
            [(0, 0), (0, 0)],
            self.timestamp,
            (0.0018, 0),
            hours=1,
            ignition_times=[self.timestamp, self.timestamp + timedelta(minutes=30)],
            spread_speeds_m_per_hour=[100, 400],
        )

        result = simulation.run()

        self.assertEqual(result.estimated_arrival, self.timestamp + timedelta(hours=1))
        self.assertEqual(result.frames[-1][1], {(0, 0), (1, 0), (2, 0), (0, 1), (0, 2),
            (-1, 0), (-2, 0), (0, -1), (0, -2), (1, 1), (1, -1), (-1, 1), (-1, -1)})

    def test_requires_one_valid_speed_per_site(self):
        for speeds in ([], [-1]):
            with self.subTest(speeds=speeds), self.assertRaises(ValueError):
                WildfireSimulation(
                    [(0, 0)], self.timestamp, (0, 0), spread_speeds_m_per_hour=speeds
                ).run()

    def test_returns_arrivals_in_ignition_order_and_keeps_the_earliest(self):
        simulation = WildfireSimulation(
            [(0, 0), (0.0036, 0), (0.009, 0)],
            self.timestamp,
            (0.0018, 0),
            hours=1,
            ignition_times=[self.timestamp, self.timestamp + timedelta(minutes=15), self.timestamp],
            spread_speeds_m_per_hour=[200, 400, 100],
        )

        result = simulation.run()

        first = self.timestamp + timedelta(hours=1)
        second = self.timestamp + timedelta(minutes=45)
        self.assertEqual(result.estimated_arrivals, (first, second, None))
        self.assertEqual(result.estimated_arrival, second)
        self.assertEqual(first_arrival_site(result.estimated_arrivals, second, "Site"), "Site 2")

    def test_first_arrival_summary_does_not_pick_a_winner_for_a_tie(self):
        self.assertEqual(
            first_arrival_site((self.timestamp, None, self.timestamp), self.timestamp, "Site"),
            "Sites 1, 3 (tie)",
        )
        self.assertEqual(first_arrival_site((None, None), None, "Site"), "None in this run")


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

    def test_user_supplied_count_rejects_zero_and_nonintegers(self):
        for count in ("0", "-1", "1.5", "abc"):
            with (
                self.subTest(count=count),
                patch("sys.argv", ["plot_wildfire", "--count", count]),
                patch("sys.stderr", new_callable=StringIO) as stderr,
                self.assertRaises(SystemExit) as error,
            ):
                main()
            self.assertEqual(error.exception.code, 2)
            self.assertIn("fire count must be a positive integer", stderr.getvalue())

    def test_destination_prompt_accepts_coordinates_or_a_random_slot(self):
        with patch("builtins.input", side_effect=[" -121.42 52.93 ", "", "oops"]):
            self.assertEqual(ask_destination(1), (-121.42, 52.93))
            self.assertIsNone(ask_destination(2))
            with self.assertRaisesRegex(ValueError, "longitude latitude"):
                ask_destination(3)

    def test_evacuation_count_must_be_positive(self):
        with (
            patch("sys.argv", ["plot_wildfire", "--evacuation-count", "0"]),
            patch("sys.stderr", new_callable=StringIO) as stderr,
            self.assertRaises(SystemExit),
        ):
            main()
        self.assertIn("--evacuation-count must be a positive integer", stderr.getvalue())

    def test_wind_requires_bearing_and_a_speed_or_factors(self):
        for args, message in (
            (["--wind-factors", "2", "0.5"], "--wind-factors requires --wind-toward"),
            (["--wind-speed-kmh", "20"], "--wind-speed-kmh requires --wind-toward"),
            (["--wind-toward", "90"], "--wind-toward requires --wind-speed-kmh or --wind-factors"),
        ):
            with (
                self.subTest(args=args),
                patch("sys.argv", ["plot_wildfire", *args]),
                patch("sys.stderr", new_callable=StringIO) as stderr,
                self.assertRaises(SystemExit) as error,
            ):
                main()
            self.assertEqual(error.exception.code, 2)
            self.assertIn(message, stderr.getvalue())

    def test_model_draw_of_zero_is_not_replaced_with_an_ignition(self):
        with (
            patch("simulation.plot_wildfire.CSV_DIRECTORY", self.directory),
            patch("sys.argv", ["plot_wildfire", "--random"]),
            patch("simulation.plot_wildfire.HourlyIgnitionModel.fit_timestamps") as fit,
            patch("builtins.print") as report,
        ):
            fit.return_value.means = {(7, 16): 0.1}
            fit.return_value.sample.return_value = 0
            main()
        report.assert_called_once()
        self.assertIn("0 fire starts", report.call_args.args[0])

    @unittest.skipUnless(find_spec("matplotlib"), "Matplotlib is needed for the plot.")
    def test_synthetic_scenarios_show_all_sites_and_the_union_of_reached_cells(self):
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

        self.addCleanup(plt.close, "all")
        for args, expected, expected_area in (
            ([], 1, None),
            (["--count", "3", "--point", "-121.05", "52.95", "--point", "-121.9", "52.1"], 3, None),
            (["--count", "2", "--point", "-121.5", "52.5", "--point", "-121.5001", "52.5",
              "--speed-m-per-hour", "0"], 2, 1),
        ):
            with (
                self.subTest(expected=expected),
                patch("simulation.plot_wildfire.CSV_DIRECTORY", self.directory),
                patch("sys.argv", ["plot_wildfire", "--seed", "42", *args]),
                patch("matplotlib.widgets.Slider", side_effect=capture_slider),
                patch.object(FigureCanvasAgg, "draw"),
                patch.object(plt, "show"),
            ):
                main()
                figure = plt.gcf()
                map_axis, area_axis, notes_axis, *_ = figure.axes
                self.assertEqual(len(map_axis.collections[1].get_offsets()), expected)
                sliders[-1].set_val(585)
                self.assertEqual(notes_axis.tables[0][5, 1].get_text().get_text(), f"{expected} / {expected}")
                self.assertTrue(map_axis.get_visible())
                self.assertEqual(
                    [axis for axis in figure.axes if axis.get_title().startswith("Spread map")],
                    [map_axis],
                )
                count = len(map_axis.collections[0].get_paths())
                self.assertGreater(count, 0)
                self.assertEqual(count, area_axis.lines[0].get_ydata()[585])
                self.assertEqual(area_axis.get_title(), f"Total burned area · {count:,} ha")
                if expected_area is not None:
                    self.assertEqual(count, expected_area)
                self.assertEqual(len(notes_axis.tables), 1)
                if expected == 3:
                    self.assertEqual(notes_axis.tables[0][2, 1].get_text().get_text(), "Site 1")
                plt.close(figure)

    @unittest.skipUnless(find_spec("matplotlib"), "Matplotlib is needed for the plot.")
    def test_plot_counts_ignition_sites_as_the_minute_slider_advances(self):
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.backend_bases import MouseEvent, PickEvent
        from matplotlib.widgets import Button, Slider

        sliders = []
        buttons = {}

        def capture_slider(*args, **kwargs):
            slider = Slider(*args, **kwargs)
            sliders.append(slider)
            return slider

        def capture_button(axis, label):
            button = Button(axis, label)
            buttons[label] = button
            return button

        path = self.directory / "BC Fire Points 2022-2024.csv"
        with path.open("a", encoding="utf-8", newline="") as stream:
            csv.writer(stream).writerow(["2024", "Q004", -121.51, 52.51, "2024-07-19 6:48:40 PM"])

        self.addCleanup(plt.close, "all")
        with (
            patch("simulation.plot_wildfire.CSV_DIRECTORY", self.directory),
            patch("sys.argv", ["plot_wildfire", "--fire-number", "Q001", "--fire-number", "Q004"]),
            patch("matplotlib.widgets.Slider", side_effect=capture_slider),
            patch("matplotlib.widgets.Button", side_effect=capture_button),
            patch.object(plt, "show"),
        ):
            main()
            figure = plt.gcf()
            map_axis, area_axis, notes_axis, *_ = figure.axes
            self.assertLess(map_axis.get_ylim()[1], 5)
            self.assertGreater(max(map_axis.lines[0].get_ydata()), 20)
            self.assertEqual(list(area_axis.lines[0].get_xdata()), list(range(721)))
            self.assertFalse(area_axis.texts)
            notes = notes_axis.tables[0]
            self.assertEqual(notes[1, 1].get_text().get_text(), "1 / 2")
            self.assertEqual(notes[2, 1].get_text().get_text(), "Site 1")
            self.assertEqual(notes[3, 1].get_text().get_text(), "Jul 19, 23:18")
            self.assertEqual(notes[4, 1].get_text().get_text(), "300 min left")
            self.assertEqual(notes[5, 1].get_text().get_text(), "1 / 2")
            sliders[0].set_val(29)
            sites = map_axis.collections[1]
            self.assertEqual(len(sites.get_offsets()), 2)
            self.assertEqual(len({tuple(color) for color in sites.get_edgecolors()}), 2)
            sliders[0].set_val(30)
            self.assertEqual(len({tuple(color) for color in sites.get_edgecolors()}), 1)
            self.assertEqual(notes[5, 1].get_text().get_text(), "2 / 2")
            sliders[0].set_val(300)
            self.assertEqual(notes[4, 1].get_text().get_text(), "Reached")
            figure.set_size_inches(10, 6)
            figure.canvas.draw()
            renderer = figure.canvas.get_renderer()
            self.assertFalse(figure.legends[0].get_window_extent(renderer).overlaps(map_axis.bbox))
            self.assertEqual(len(notes_axis.tables), 1)
            self.assertNotIn("More arrivals", buttons)
            self.assertNotIn("Fit all", buttons)
            for cell in notes.get_celld().values():
                text = cell.get_text().get_window_extent(renderer)
                self.assertLessEqual(text.x1, cell.get_window_extent(renderer).x1)
            self.assertLessEqual(
                notes_axis.texts[0].get_window_extent(renderer).x1, notes_axis.bbox.x1
            )

            def click(label):
                x, y = buttons[label].ax.transAxes.transform((0.5, 0.5))
                for name in ("button_press_event", "button_release_event"):
                    event = MouseEvent(name, figure.canvas, x, y, button=1)
                    figure.canvas.callbacks.process(name, event)

            south, north = map_axis.get_ylim()
            click("+")
            zoom_south, zoom_north = map_axis.get_ylim()
            self.assertGreater(zoom_south, south)
            self.assertLess(zoom_north, north)
            click("−")
            self.assertAlmostEqual(map_axis.get_ylim()[0], south)
            self.assertAlmostEqual(map_axis.get_ylim()[1], north)
            east, north = sites.get_offsets()[1]
            x, y = map_axis.transData.transform((east, north))
            press = MouseEvent("button_press_event", figure.canvas, x, y, button=1)
            pick = PickEvent("pick_event", figure.canvas, press, sites, ind=[1])
            figure.canvas.callbacks.process("pick_event", pick)
            self.assertEqual(map_axis.get_title(), "Spread map · Site 2")
            self.assertAlmostEqual(sum(map_axis.get_xlim()) / 2, east)
            self.assertEqual(sliders[0].val, 300)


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

    def test_outline_skips_the_shared_edge_of_adjacent_burned_cells(self):
        cells = {(0, 0), (1, 0)}
        segments = cell_outline_segments(cells, cell_vertices(cells, 1))

        self.assertEqual(len(segments), 6)
        self.assertNotIn(((0.5, -0.5), (0.5, 0.5)), segments)
