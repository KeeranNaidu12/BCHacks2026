from bisect import bisect_right
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from itertools import pairwise
from math import dist, hypot, isfinite, log, sqrt
from random import Random

from .entities import EvacuationSimulation, MCTSNode
from .wildfire_simulation import Cell, SpreadResult


@dataclass(frozen=True)
class RoutePlan:
    cells: tuple[Cell, ...]
    arrival_hours: tuple[float, ...]
    minimum_buffer_minutes: float
    destination_wait_minutes: float | None = None

    @property
    def travel_minutes(self) -> float:
        return 60 * (self.arrival_hours[-1] - self.arrival_hours[0])

    def distance_km(self, cell_size_m: float) -> float:
        return cell_size_m / 1000 * sum(dist(start, end) for start, end in pairwise(self.cells))

    def crossing_checks(self) -> Iterator[tuple[Cell, float]]:
        yield self.cells[0], self.arrival_hours[0]
        for source, destination, start, end in zip(
            self.cells[:-1], self.cells[1:], self.arrival_hours[:-1], self.arrival_hours[1:],
            strict=True,
        ):
            yield from _move_checks(source, destination, start, end)

    def cell_at(self, elapsed_hours: float) -> Cell:
        for cell, start, end in zip(self.cells[:-1], self.arrival_hours[:-1], self.arrival_hours[1:], strict=True):
            if elapsed_hours < start + (end - start) / 2:
                return cell
        return self.cells[-1]

    def position_at(self, elapsed_hours: float) -> tuple[float, float]:
        if elapsed_hours <= self.arrival_hours[0]:
            return self.cells[0]
        index = bisect_right(self.arrival_hours, elapsed_hours) - 1
        if index >= len(self.cells) - 1:
            return self.cells[-1]
        start, end = self.arrival_hours[index:index + 2]
        fraction = (elapsed_hours - start) / (end - start)
        (x, y), (nx, ny) = self.cells[index:index + 2]
        return x + fraction * (nx - x), y + fraction * (ny - y)


@dataclass(frozen=True)
class RouteAssessment:
    route: RoutePlan | None
    wait_outside_horizon: bool = False


def _move_checks(source: Cell, destination: Cell, start: float, end: float) -> Iterator[tuple[Cell, float]]:
    x, y = source
    nx, ny = destination
    midpoint = start + (end - start) / 2
    yield destination, end
    yield source, midpoint
    if nx != x and ny != y:
        yield (nx, y), midpoint
        yield (x, ny), midpoint


@dataclass
class _SearchNode:
    plan: RoutePlan
    children: list["_SearchNode"] = field(default_factory=list)
    untried: list[RoutePlan] | None = None
    visits: int = 0
    total_score: float = 0

    def selection_score(self, parent_visits: int, horizon_minutes: float) -> float:
        mean_reward = self.total_score / self.visits
        return mean_reward / horizon_minutes + sqrt(2 * log(parent_visits) / self.visits)


def plan_route(
    simulation: EvacuationSimulation,
    spread: SpreadResult,
    *,
    departure_hours: float = 0,
    travel_speed_m_per_hour: float = 4000,
    iterations: int = 300,
    max_moves: int = 32,
    seed: int | None = None,
    wait_minutes: float | None = None,
) -> RoutePlan | None:
    """Compare reachable grid routes in a fixed training scenario, not real roads."""
    return assess_route(
        simulation, spread, departure_hours=departure_hours,
        travel_speed_m_per_hour=travel_speed_m_per_hour, iterations=iterations,
        max_moves=max_moves, seed=seed, wait_minutes=wait_minutes,
    ).route


def assess_route(
    simulation: EvacuationSimulation,
    spread: SpreadResult,
    *,
    departure_hours: float = 0,
    travel_speed_m_per_hour: float = 4000,
    iterations: int = 300,
    max_moves: int = 32,
    seed: int | None = None,
    wait_minutes: float | None = None,
) -> RouteAssessment:
    """Find a modeled route and report if a candidate wait extends beyond the run."""
    if not isfinite(departure_hours) or departure_hours < 0:
        raise ValueError("Departure time must be finite and nonnegative.")
    if not isfinite(travel_speed_m_per_hour) or travel_speed_m_per_hour <= 0:
        raise ValueError("Travel speed must be finite and positive.")
    if wait_minutes is not None and (not isfinite(wait_minutes) or wait_minutes < 0):
        raise ValueError("Destination wait must be finite and nonnegative.")
    if any(type(value) is not int or value < 1 for value in (iterations, max_moves)):
        raise ValueError("Iterations and max moves must be positive integers.")
    if (
        not spread.frames or spread.cell_size_m != simulation.cell_size_m
        or spread.first_arrival_hours.keys() != spread.frames[-1][1]
    ):
        raise ValueError("Planning requires a matching spread result with cell arrival times.")

    horizon = spread.frames[-1][0]
    start = simulation.initial_node().current_position
    goals = frozenset(simulation.destination_cells)
    rng = Random(seed)
    wait_outside_horizon = False

    def buffer_at(cell: Cell, crossing_hour: float) -> float:
        return 60 * (spread.first_arrival_hours.get(cell, horizon) - crossing_hour)

    def finish(plan: RoutePlan) -> RoutePlan | None:
        nonlocal wait_outside_horizon
        cell = plan.cells[-1]
        if cell not in goals:
            return None
        if wait_minutes is None:
            return plan
        wait_end = plan.arrival_hours[-1] + wait_minutes / 60
        fire_arrival = spread.first_arrival_hours.get(cell)
        if fire_arrival is not None and fire_arrival <= wait_end:
            return None
        if wait_end >= horizon:
            wait_outside_horizon = True
            return None
        return replace(
            plan,
            minimum_buffer_minutes=min(plan.minimum_buffer_minutes, buffer_at(cell, wait_end)),
            destination_wait_minutes=wait_minutes,
        )

    start_buffer = buffer_at(start, departure_hours)
    if start_buffer <= 0:
        return RouteAssessment(None)
    initial = RoutePlan((start,), (departure_hours,), start_buffer)
    if (finished := finish(initial)) is not None:
        return RouteAssessment(finished)

    def successors(plan: RoutePlan) -> list[RoutePlan]:
        x, y = plan.cells[-1]
        elapsed = plan.arrival_hours[-1]
        moves_left = max_moves - len(plan.cells)
        if moves_left < 0:
            return []
        options = []
        node = MCTSNode.for_cell((x, y)) if (x, y) in goals else simulation.node_at((x, y))
        for destination in node.possible_moves:
            nx, ny = destination
            if destination in plan.cells or all(
                max(abs(nx - gx), abs(ny - gy)) > moves_left for gx, gy in goals
            ):
                continue
            step = spread.cell_size_m * hypot(nx - x, ny - y) / travel_speed_m_per_hour
            end = elapsed + step
            buffer = min(
                plan.minimum_buffer_minutes,
                *(buffer_at(cell, hour) for cell, hour in _move_checks((x, y), destination, elapsed, end)),
            )
            if buffer > 0:
                options.append(RoutePlan((*plan.cells, destination), (*plan.arrival_hours, end), buffer))
        return options

    root = _SearchNode(initial)
    best = None
    for _ in range(iterations):
        node = root
        visited = [node]
        while finish(node.plan) is None:
            if node.untried is None:
                node.untried = successors(node.plan)
            if node.untried:
                child = _SearchNode(node.untried.pop(rng.randrange(len(node.untried))))
                node.children.append(child)
                visited.append(child)
                node = child
                break
            if not node.children:
                break
            node = max(node.children, key=lambda child: child.selection_score(node.visits, horizon * 60))
            visited.append(node)

        outcome = node.plan
        finished = finish(outcome)
        while finished is None:
            moves = successors(outcome)
            if not moves:
                break
            moves.sort(key=lambda option: min(
                hypot(option.cells[-1][0] - gx, option.cells[-1][1] - gy) for gx, gy in goals
            ))
            outcome = rng.choice(moves[:3])
            finished = finish(outcome)

        score = 0.0
        if finished is not None:
            score = finished.minimum_buffer_minutes
            if best is None or (score, -finished.travel_minutes) > (
                best.minimum_buffer_minutes, -best.travel_minutes
            ):
                best = finished
        for explored in visited:
            explored.visits += 1
            explored.total_score += score
    return RouteAssessment(best, best is None and wait_outside_horizon)
