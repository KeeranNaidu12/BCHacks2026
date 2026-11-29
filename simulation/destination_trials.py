from collections.abc import Iterable, Iterator, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace
from functools import partial
from itertools import batched
from math import ceil, inf, isfinite
import os
from random import Random

from .entities import EvacuationSimulation
from .mcts import RoutePlan, plan_route
from .wildfire_simulation import SpreadResult, WindEffect


@dataclass(frozen=True)
class DestinationScore:
    route: RoutePlan
    destination_passes: int
    route_passes: int
    trials: int


def score_routes(
    routes: Sequence[RoutePlan | None], spreads: Iterable[SpreadResult], *, wait_minutes: float,
) -> tuple[DestinationScore | None, ...]:
    if not isfinite(wait_minutes) or wait_minutes < 0:
        raise ValueError("Destination wait must be finite and nonnegative.")
    checks = {
        index: (route.cells[-1], route.arrival_hours[-1] + wait_minutes / 60, tuple(route.crossing_checks()))
        for index, route in enumerate(routes) if route is not None
    }
    destination_passes = [0] * len(routes)
    route_passes = [0] * len(routes)
    trials = 0
    for spread in spreads:
        trials += 1
        for index, (destination, wait_end, crossings) in checks.items():
            if not spread.frames or spread.frames[-1][0] < wait_end:
                raise ValueError("Trial ends before the route or its destination wait can be checked.")
            fire_arrival = spread.first_arrival_hours.get
            if fire_arrival(destination, inf) <= wait_end:
                continue
            destination_passes[index] += 1
            if all(fire_arrival(cell, inf) > hour for cell, hour in crossings):
                route_passes[index] += 1
    if checks and not trials:
        raise ValueError("At least one trial is required to score routes.")
    return tuple(
        DestinationScore(route, destination_passes[index], route_passes[index], trials)
        if route is not None else None
        for index, route in enumerate(routes)
    )


def _trial_conditions(
    simulation: EvacuationSimulation, trials: int, speed_range: tuple[int, int] | None, seed: int | None,
) -> Iterator[tuple[WindEffect, Sequence[float] | None]]:
    rng = Random(seed)
    for _ in range(trials):
        wind = WindEffect.from_speed(rng.random() * 360, rng.uniform(0, 40))
        speeds = (
            tuple(rng.randint(*speed_range) for _ in simulation.fire_points)
            if speed_range is not None else simulation.spread_speeds_m_per_hour
        )
        yield wind, speeds


def _score_trial_batch(conditions, *, simulation, routes, hours, wait_minutes):
    base = replace(simulation, hours=hours, step_minutes=max(1, ceil(hours * 60)))
    spreads = (
        replace(base, wind=wind, spread_speeds_m_per_hour=speeds).run()
        for wind, speeds in conditions
    )
    return score_routes(routes, spreads, wait_minutes=wait_minutes)


def assess_destinations(
    simulation: EvacuationSimulation, reference: SpreadResult, *, trials: int,
    departure_hours: float, travel_speed_m_per_hour: float, wait_minutes: float | None,
    speed_range: tuple[int, int] | None, seed: int | None, require_reference_wait: bool = False,
    iterations: int = 300, workers: int = 1,
) -> tuple[DestinationScore | None, ...]:
    """Score one fixed reference route per destination across shared training trials."""
    if type(trials) is not int or trials < 1:
        raise ValueError("Probability trials must be a positive integer.")
    if type(workers) is not int or workers < 1:
        raise ValueError("Probability workers must be a positive integer.")
    routes: list[RoutePlan | None] = []
    horizon = reference.frames[-1][0]
    wait = wait_minutes if wait_minutes is not None else 0
    destinations = (simulation.safe_zone,) if simulation.safe_zone is not None else simulation.safe_zones
    inputs = dict(
        departure_hours=departure_hours, travel_speed_m_per_hour=travel_speed_m_per_hour,
        seed=seed, iterations=iterations,
    )
    for point in destinations:
        single = replace(simulation, safe_zone=point, safe_zones=())
        route = plan_route(single, reference, wait_minutes=wait_minutes, **inputs)
        if route is None and wait > 0 and not require_reference_wait:
            route = plan_route(single, reference, **inputs)
        if route is not None and route.arrival_hours[-1] + wait / 60 > horizon:
            route = None
        routes.append(route)
    latest = max((route.arrival_hours[-1] + wait / 60 for route in routes if route), default=None)
    if latest is None:
        return (None,) * len(routes)
    hours = min(horizon, ceil(latest * 60) / 60)
    conditions = _trial_conditions(simulation, trials, speed_range, seed)
    score_batch = partial(_score_trial_batch, simulation=simulation, routes=routes, hours=hours, wait_minutes=wait)
    workers = min(workers, trials, os.cpu_count() or 1)
    if os.name == "nt":
        workers = min(workers, 61)
    if workers == 1:
        return score_batch(conditions)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        results = tuple(pool.map(score_batch, batched(conditions, (trials + workers - 1) // workers)))
    totals = []
    for route, parts in zip(routes, zip(*results, strict=True), strict=True):
        totals.append(DestinationScore(
            route, sum(part.destination_passes for part in parts if part is not None),
            sum(part.route_passes for part in parts if part is not None), trials,
        ) if route is not None else None)
    return tuple(totals)
