import unittest
from datetime import datetime, timedelta
from random import Random

from simulation import WildfireSimulation
from simulation.entities import EvacuationSimulation, MCTSNode, fill_destinations


class MCTSNodeTests(unittest.TestCase):
    def test_node_generates_the_eight_immediate_moves(self):
        node = MCTSNode.for_cell((3, 4))

        self.assertEqual(node.current_position, (3, 4))
        self.assertEqual(
            set(node.possible_moves),
            {(2, 3), (2, 4), (2, 5), (3, 3), (3, 5), (4, 3), (4, 4), (4, 5)},
        )

    def test_node_can_use_a_supplied_subset_or_no_moves(self):
        allowed = [(1, 0), (0, 1)]
        node = MCTSNode.for_cell((0, 0), allowed)
        allowed.append((-1, 0))

        self.assertEqual(node.possible_moves, ((1, 0), (0, 1)))
        self.assertEqual(MCTSNode.for_cell((0, 0), []).possible_moves, ())

    def test_node_rejects_more_than_eight_moves(self):
        with self.assertRaisesRegex(ValueError, "at most eight"):
            MCTSNode.for_cell((0, 0), [(1, 0)] * 9)

    def test_node_rejects_repeated_or_nonadjacent_moves(self):
        for moves in ([(1, 0), (1, 0)], [(0, 0)], [(2, 1)]):
            with self.subTest(moves=moves), self.assertRaisesRegex(ValueError, "immediately adjacent"):
                MCTSNode.for_cell((0, 0), moves)


class EvacuationSimulationTests(unittest.TestCase):
    timestamp = datetime(2026, 7, 18, 16)

    def test_initial_node_uses_the_fire_grid_but_keeps_eight_candidate_moves(self):
        simulation = EvacuationSimulation(
            [(0, 0)], self.timestamp, (0.0009, 0),
            cell_size_m=50, neighbor_radius_cells=3, safe_zone=(0.0018, 0.0009),
        )

        node = simulation.initial_node()

        self.assertEqual(node.current_position, (2, 0))
        self.assertEqual(len(node.possible_moves), 8)
        self.assertIn((3, 1), node.possible_moves)
        self.assertNotIn((4, 1), node.possible_moves)
        self.assertEqual(simulation.destination_cell, (4, 2))

    def test_destination_node_has_no_further_moves(self):
        simulation = EvacuationSimulation(
            [(0, 0)], self.timestamp, (0, 0), cell_size_m=100, safe_zone=(0.0009, 0),
        )

        self.assertFalse(simulation.is_goal(simulation.initial_node().current_position))
        self.assertTrue(simulation.is_goal((1, 0)))
        self.assertEqual(simulation.node_at((1, 0)).possible_moves, ())

    def test_inherited_run_still_estimates_arrival_at_the_current_position(self):
        simulation = EvacuationSimulation(
            [(0, 0)], self.timestamp, (0.0009, 0),
            hours=1, cell_size_m=100, speed_m_per_hour=200, safe_zone=(0.0027, 0),
        )

        self.assertEqual(simulation.run().estimated_arrival, self.timestamp + timedelta(minutes=30))

    def test_node_at_can_take_filtered_moves_from_a_caller(self):
        simulation = EvacuationSimulation(
            [(0, 0)], self.timestamp, (0, 0), cell_size_m=100, safe_zone=(0.0027, 0),
        )

        self.assertEqual(simulation.node_at((1, 0), [(2, 0)]).possible_moves, ((2, 0),))

    def test_multiple_destinations_are_terminal(self):
        simulation = EvacuationSimulation(
            [(0, 0)], self.timestamp, (0, 0), cell_size_m=100,
            safe_zones=((0.0009, 0), (0, 0.0018)),
        )

        self.assertEqual(simulation.destination_cells, ((1, 0), (0, 2)))
        self.assertTrue(all(simulation.is_goal(cell) for cell in simulation.destination_cells))
        self.assertEqual(simulation.node_at((0, 2)).possible_moves, ())

    def test_destinations_in_the_same_cell_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "distinct grid cells"):
            EvacuationSimulation(
                [(0, 0)], self.timestamp, (0, 0), cell_size_m=100,
                safe_zones=((0.0009, 0), (0.00091, 0)),
            )

    def test_missing_destinations_are_seeded_and_do_not_replace_provided_coordinates(self):
        simulation = WildfireSimulation([(0, 0)], self.timestamp, (0, 0), cell_size_m=100)
        provided = (0.0009, 0)
        inputs = (None, provided)
        destinations = fill_destinations(simulation, 3, inputs, Random(7))

        self.assertEqual(destinations, fill_destinations(simulation, 3, inputs, Random(7)))
        self.assertEqual(destinations[1], provided)
        cells = [simulation.cell_for(position) for position in destinations]
        self.assertEqual(len(set(cells)), 3)
        self.assertTrue(all(4 <= max(abs(x), abs(y)) <= 12 for x, y in (cells[0], cells[2])))
        with self.assertRaisesRegex(ValueError, "More destination coordinates"):
            fill_destinations(simulation, 1, inputs, Random(7))
