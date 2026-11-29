import unittest
from datetime import datetime
from importlib.util import find_spec
from io import StringIO
from unittest.mock import Mock, patch

from simulation import SpreadResult, WildfireSimulation
from simulation.destination_trials import DestinationScore
from simulation.entities import EvacuationSimulation, MCTSNode
from simulation.mcts import RoutePlan, assess_route, plan_route


class RoutePlannerTests(unittest.TestCase):
    timestamp = datetime(2026, 7, 18, 16)

    def simulation(self, *, hours=6):
        return EvacuationSimulation(
            [(0, 0)], self.timestamp, (0, 0), safe_zone=(0.0018, 0),
            hours=hours, cell_size_m=100,
        )

    def spread(self, deadlines, *, hours=6):
        return SpreadResult(((hours, frozenset(deadlines)),), (), 100, deadlines)

    def test_spread_result_records_first_cell_arrival_between_frames(self):
        result = WildfireSimulation(
            [(0, 0)], self.timestamp, (0.0009, 0),
            hours=1, step_minutes=60, cell_size_m=100, speed_m_per_hour=200,
        ).run()

        self.assertNotIn((1, 0), result.frames[0][1])
        self.assertIn((1, 0), result.frames[-1][1])
        self.assertEqual(result.first_arrival_hours[(1, 0)], 0.5)

    def test_mcts_prefers_a_bigger_buffer_to_the_faster_direct_route(self):
        simulation = self.simulation()
        route = plan_route(
            simulation, self.spread({(1, 0): 1.75}),
            travel_speed_m_per_hour=100, max_moves=4, seed=7,
        )

        self.assertIsNotNone(route)
        self.assertEqual(route.cells[0], (0, 0))
        self.assertEqual(route.cells[-1], (2, 0))
        self.assertNotIn((1, 0), route.cells)
        self.assertEqual(route.travel_minutes, 240)
        self.assertEqual(route.minimum_buffer_minutes, 120)
        x, y = route.cells[1]
        self.assertEqual(route.position_at(0.5), (x / 2, y / 2))
        self.assertEqual(route.position_at(6), (2, 0))

    def test_does_not_cross_a_burned_corner_on_a_diagonal(self):
        simulation = EvacuationSimulation(
            [(0, 0)], self.timestamp, (0, 0), safe_zone=(0.0009, 0.0009), cell_size_m=100,
        )

        self.assertIsNone(plan_route(
            simulation, self.spread({(1, 0): 0}), max_moves=1, seed=7,
        ))

    def test_no_route_when_start_is_reached_or_goal_cannot_be_checked(self):
        simulation = self.simulation()

        self.assertIsNone(plan_route(simulation, self.spread({(0, 0): 0}), seed=7))
        self.assertIsNone(plan_route(
            simulation, self.spread({}, hours=1), travel_speed_m_per_hour=100, seed=7,
        ))

    def test_burned_neighbours_leave_one_way_out_until_the_ring_closes(self):
        simulation = self.simulation()
        neighbours = MCTSNode.for_cell((0, 0)).possible_moves
        open_ring = self.spread({cell: 0 for cell in neighbours if cell != (1, 0)})
        closed_ring = self.spread({cell: 0 for cell in neighbours})

        plan = plan_route(simulation, open_ring, max_moves=2, seed=7)

        self.assertIsNotNone(plan)
        self.assertEqual(plan.cells, ((0, 0), (1, 0), (2, 0)))
        self.assertIsNone(plan_route(simulation, closed_ring, max_moves=2, seed=7))

    def test_mcts_can_choose_the_second_destination_when_the_first_is_reached_by_fire(self):
        simulation = EvacuationSimulation(
            [(0, 0)], self.timestamp, (0, 0), cell_size_m=100,
            safe_zones=((0.0018, 0), (-0.0018, 0)),
        )

        plan = plan_route(simulation, self.spread({(2, 0): 0}), max_moves=2, seed=7)

        self.assertIsNotNone(plan)
        self.assertEqual(plan.cells[-1], (-2, 0))

    def test_wait_counts_toward_the_smallest_buffer(self):
        route = plan_route(
            self.simulation(), self.spread({}), travel_speed_m_per_hour=100,
            max_moves=2, seed=7, wait_minutes=90,
        )

        self.assertIsNotNone(route)
        self.assertEqual(route.travel_minutes, 120)
        self.assertEqual(route.destination_wait_minutes, 90)
        self.assertEqual(route.minimum_buffer_minutes, 150)

    def test_failed_wait_at_a_destination_does_not_block_traversing_the_cell(self):
        simulation = EvacuationSimulation(
            [(0, 0)], self.timestamp, (0, 0), cell_size_m=100,
            safe_zones=((0.0009, 0), (0.0027, 0)),
        )
        fire_arrivals = {cell: 0 for cell in MCTSNode.for_cell((0, 0)).possible_moves if cell != (1, 0)}
        fire_arrivals[(1, 0)] = 2
        route = plan_route(
            simulation, self.spread(fire_arrivals), travel_speed_m_per_hour=100,
            max_moves=3, seed=7, wait_minutes=90,
        )

        self.assertIsNotNone(route)
        self.assertEqual(route.cells, ((0, 0), (1, 0), (2, 0), (3, 0)))
        self.assertEqual(route.minimum_buffer_minutes, 30)

    def test_wait_beyond_the_horizon_is_unknown_not_a_pass(self):
        assessment = assess_route(
            self.simulation(hours=2.5), self.spread({}, hours=2.5), travel_speed_m_per_hour=100,
            max_moves=2, seed=7, wait_minutes=45,
        )

        self.assertIsNone(assessment.route)
        self.assertTrue(assessment.wait_outside_horizon)

    def test_fire_reaching_the_destination_at_the_end_of_the_wait_fails(self):
        simulation = EvacuationSimulation(
            [(0, 0)], self.timestamp, (0, 0), safe_zone=(0, 0), cell_size_m=100,
        )
        assessment = assess_route(
            simulation, self.spread({(0, 0): 1}), iterations=5, seed=7, wait_minutes=60,
        )

        self.assertIsNone(assessment.route)
        self.assertFalse(assessment.wait_outside_horizon)

    def test_invalid_waits_are_rejected(self):
        for wait in (-1, float("inf"), float("nan")):
            with self.subTest(wait=wait), self.assertRaisesRegex(ValueError, "Destination wait"):
                plan_route(self.simulation(), self.spread({}), wait_minutes=wait)


@unittest.skipUnless(find_spec("matplotlib"), "Matplotlib is needed for playback.")
class RoutePlaybackTests(unittest.TestCase):
    def test_replay_automatically_relocates_from_a_threatened_destination(self):
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.widgets import Button, Slider
        from simulation.plot_wildfire import DEMO_SCENARIO_START, main

        buttons, sliders = {}, []

        def capture_button(axis, label):
            button = Button(axis, label)
            buttons[label] = button
            return button

        def capture_slider(*args, **kwargs):
            slider = Slider(*args, **kwargs)
            sliders.append(slider)
            return slider

        argv = [
            "plot_wildfire", "--count", "1", "--point", "0", "0", "--bbox", "-1", "-1", "1", "1",
            "--target", "0.0009", "0", "--safe-zone", "0.0009", "0", "--safe-zone", "0.0018", "0",
            "--speed-m-per-hour", "200",
        ]
        self.addCleanup(plt.close, "all")
        with (
            patch("sys.argv", argv),
            patch("simulation.plot_wildfire.fire_points_in_bbox", return_value={}),
            patch("simulation.plot_wildfire.random_ignitions", return_value=[(DEMO_SCENARIO_START, (0, 0))]),
            patch("matplotlib.widgets.Button", side_effect=capture_button),
            patch("matplotlib.widgets.Slider", side_effect=capture_slider),
            patch.object(plt, "show"),
        ):
            main()
            map_axis, _, notes_axis, *_ = plt.gcf().axes
            route = next(line for line in map_axis.lines if line.get_label() == "MCTS route")
            traveller = next(collection for collection in map_axis.collections if collection.get_zorder() == 6)
            caption = notes_axis.texts[0]
            status = notes_axis.tables[0][4, 1].get_text()
            self.assertNotIn("Depart now", buttons)
            self.assertIn("Chosen destination: D1.", caption.get_text())

            sliders[0].set_val(28)
            self.assertIn("Chosen destination: D1.", caption.get_text())
            sliders[0].set_val(29)
            self.assertIn("Fire warning at D1 · minute 28.25.", caption.get_text())
            self.assertIn("Chosen destination: D2.", caption.get_text())
            self.assertEqual(tuple(route.get_xdata()), (0.1, 0.2))

            sliders[0].set_val(30)
            self.assertEqual(status.get_text(), "30.0 min")
            sliders[0].set_val(60)
            self.assertIn("Fire warning at D2 · minute 58.25.", caption.get_text())
            self.assertIn("No modeled exit found.", caption.get_text())
            self.assertEqual(len(route.get_xdata()), 0)
            self.assertEqual(status.get_text(), "Reached")
            self.assertEqual(tuple(traveller.get_offsets()[0]), (0.2, 0))

            sliders[0].set_val(28)
            self.assertIn("Chosen destination: D1.", caption.get_text())
            self.assertEqual(tuple(traveller.get_offsets()[0]), (0.1, 0))

    def test_probability_mode_picks_full_route_clearance_over_destination_clearance(self):
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from simulation.plot_wildfire import main

        argv = [
            "plot_wildfire", "--seed", "42", "--point", "-121.42", "52.93",
            "--target", "-121.42", "52.928", "--safe-zone", "-121.42", "52.927",
            "--safe-zone", "-121.42", "52.926", "--speed-m-per-hour", "0",
            "--wait-minutes", "10", "--probability-trials", "10",
            "--probability-workers", "3", "--mcts-iterations", "600",
        ]
        first = DestinationScore(RoutePlan(((0, -2), (0, -3)), (0, 0.025), 10), 10, 3, 10)
        second = DestinationScore(RoutePlan(((0, -2), (0, -3), (0, -4)), (0, 0.025, 0.05), 10), 8, 7, 10)
        self.addCleanup(plt.close, "all")
        with (
            patch("sys.argv", argv),
            patch("sys.stdout", new_callable=StringIO) as stdout,
            patch("simulation.plot_wildfire.fire_points_in_bbox", return_value={}),
            patch("simulation.evacuation_planner.assess_destinations", return_value=(first, second)) as assess,
            patch.object(plt, "show"),
        ):
            main()
            map_axis, _, notes_axis, *_ = plt.gcf().axes
            caption = notes_axis.texts[0].get_text()
            self.assertIn("Chosen destination: D2.", caption)
            self.assertIn("Reference buffer: 10.0 min.", caption)
            self.assertIn("D2: 70%", [text.get_text() for text in map_axis.texts])
            self.assertIn("D2: 80.0% (8/10) | 70.0% (7/10)", stdout.getvalue())
            self.assertEqual(assess.call_args.kwargs["workers"], 3)
            self.assertEqual(assess.call_args.kwargs["iterations"], 600)

    def test_fire_keeps_playing_after_the_traveller_arrives(self):
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from matplotlib.widgets import Slider
        from simulation.plot_wildfire import main

        timer, sliders = Mock(), []

        def capture_slider(*args, **kwargs):
            slider = Slider(*args, **kwargs)
            sliders.append(slider)
            return slider

        argv = [
            "plot_wildfire", "--seed", "42", "--point", "-121.42", "52.93",
            "--target", "-121.422", "52.928", "--safe-zone", "-121.419", "52.928",
            "--speed-m-per-hour", "0", "--wait-minutes", "10",
        ]
        self.addCleanup(plt.close, "all")
        with (
            patch("sys.argv", argv),
            patch("simulation.plot_wildfire.fire_points_in_bbox", return_value={}),
            patch("matplotlib.widgets.Slider", side_effect=capture_slider),
            patch.object(FigureCanvasAgg, "new_timer", return_value=timer),
            patch.object(FigureCanvasAgg, "draw"),
            patch.object(plt, "show"),
        ):
            main()
            map_axis, _, notes_axis, *_ = plt.gcf().axes
            self.assertTrue(any(line.get_label() == "MCTS route" for line in map_axis.lines))
            caption = notes_axis.texts[0].get_text()
            self.assertIn("Assumed wait checked: 10 min.", caption)
            self.assertIn("Responder access: unknown.", caption)
            advance = timer.add_callback.call_args.args[0]
            sliders[0].set_val(100)
            advance()
            self.assertEqual(sliders[0].val, 105)
            timer.stop.assert_not_called()
            sliders[0].set_val(715)
            advance()
            self.assertEqual(sliders[0].val, 720)
            timer.stop.assert_called_once()
