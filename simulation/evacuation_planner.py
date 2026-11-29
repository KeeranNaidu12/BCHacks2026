from collections.abc import Sequence
from dataclasses import dataclass, fields, replace
from math import isclose, isfinite
from random import Random

from .destination_trials import DestinationScore, assess_destinations
from .entities import EvacuationSimulation
from .mcts import RoutePlan, assess_route
from .wildfire_simulation import Cell, Coordinates, SpreadResult, WildfireSimulation


@dataclass(frozen=True)
class EvacuationLeg:
    """One departure decision. Destination indices refer to the original input list."""

    minute: float
    origin: Cell
    route: RoutePlan | None
    destination_index: int | None
    scores: tuple[DestinationScore | None, ...] | None = None
    previous_destination_index: int | None = None
    wait_outside_horizon: bool = False
    no_unused_destinations: bool = False
    distance_km: float | None = None
    packing_minutes: float = 0
    requested_packing_minutes: float = 0

    @property
    def selected_score(self) -> DestinationScore | None:
        if self.scores is None or self.destination_index is None:
            return None
        return self.scores[self.destination_index]


class EvacuationPlanner:
    """Plan routes and relocations in a grid-based wildfire training scenario."""

    def __init__(
        self,
        wildfire: WildfireSimulation,
        destinations: Sequence[Coordinates],
        *,
        travel_speed_m_per_hour: float = 4000,
        wait_minutes: float | None = None,
        mcts_iterations: int = 300,
        probability_trials: int | None = None,
        probability_workers: int = 1,
        spread_speed_range: tuple[int, int] | None = None,
        seed: int | None = None,
    ):
        if not isfinite(travel_speed_m_per_hour) or travel_speed_m_per_hour <= 0:
            raise ValueError("Travel speed must be finite and positive.")
        self._destinations = tuple((lon, lat) for lon, lat in destinations)
        self._simulation = EvacuationSimulation(
            **{item.name: getattr(wildfire, item.name) for item in fields(WildfireSimulation)},
            safe_zones=self._destinations,
        )
        self._route_options = dict(
            travel_speed_m_per_hour=travel_speed_m_per_hour, wait_minutes=wait_minutes,
            iterations=mcts_iterations,
        )
        self._seed = seed
        self._probability_trials = probability_trials
        self._probability_workers = probability_workers
        self._spread_speed_range = spread_speed_range
        self._warning_minutes = 1 + 30 * wildfire.cell_size_m / travel_speed_m_per_hour

    @property
    def destinations(self) -> tuple[Coordinates, ...]:
        return self._destinations

    @property
    def warning_minutes(self) -> float:
        return self._warning_minutes

    @property
    def destination_cells(self) -> tuple[Cell, ...]:
        return self._simulation.destination_cells

    def plan(
        self, departure_minute: float = 0, *, spread: SpreadResult | None = None, packing_minutes: float = 0,
    ) -> tuple[EvacuationLeg, ...]:
        """Return the initial departure and subsequent warning-driven relocations in order.

        With a packing budget, departure_minute is when packing may start, not when it ends.
        Pass a spread result from the same scenario to reuse an already-computed reference run.
        """
        if not isfinite(packing_minutes) or packing_minutes < 0:
            raise ValueError("Packing time must be finite and nonnegative.")
        reference = self._simulation.run() if spread is None else spread
        indices = tuple(range(len(self.destinations)))
        seed = self._seed
        if seed is None and packing_minutes:
            seed = Random().getrandbits(64)
        first = self._plan_leg(
            self._simulation, reference, departure_minute, indices, seed=seed,
            require_reference_wait=packing_minutes > 0,
        )
        if packing_minutes:
            first = self._try_packing(first, reference, indices, packing_minutes, seed)
        legs = [first]
        abandoned = set()
        while (route := legs[-1].route) is not None:
            cell = route.cells[-1]
            fire_hour = reference.first_arrival_hours.get(cell)
            if fire_hour is None:
                break
            minute = max(route.arrival_hours[-1] * 60, fire_hour * 60 - self.warning_minutes)
            threatened = self.destination_cells.index(cell)
            abandoned.add(threatened)
            alternatives = tuple(index for index in indices if index not in abandoned)
            if not alternatives:
                scores = (None,) * len(indices) if self._probability_trials is not None else None
                legs.append(EvacuationLeg(
                    minute, cell, None, None, scores, previous_destination_index=threatened,
                    no_unused_destinations=True,
                ))
                break
            relocation = replace(
                self._simulation, current_position=self.destinations[threatened],
                safe_zones=tuple(self.destinations[index] for index in alternatives),
            )
            legs.append(self._plan_leg(relocation, reference, minute, alternatives, seed=seed, previous=threatened))
        return tuple(legs)

    def _try_packing(
        self, immediate: EvacuationLeg, spread: SpreadResult, candidates: tuple[int, ...],
        requested_minutes: float, seed: int | None,
    ) -> EvacuationLeg:
        first = replace(immediate, requested_packing_minutes=requested_minutes)
        if immediate.route is None:
            return first
        available = immediate.route.minimum_buffer_minutes - self.warning_minutes
        delay = min(requested_minutes, available)
        if delay <= 0:
            return first
        delayed = self._plan_leg(
            self._simulation, spread, immediate.minute + delay, candidates, seed=seed, require_reference_wait=True,
        )
        if delayed.route is None:
            return first
        buffer = delayed.route.minimum_buffer_minutes
        if buffer < self.warning_minutes and not isclose(buffer, self.warning_minutes, abs_tol=1e-9):
            return first
        before, after = immediate.selected_score, delayed.selected_score
        if before is not None and (after is None or after.route_passes < before.route_passes):
            return first
        return replace(delayed, packing_minutes=delay, requested_packing_minutes=requested_minutes)

    def _plan_leg(
        self, simulation: EvacuationSimulation, spread: SpreadResult, minute: float,
        candidates: tuple[int, ...], *, seed: int | None, previous: int | None = None,
        require_reference_wait: bool = False,
    ) -> EvacuationLeg:
        options = dict(departure_hours=minute / 60, seed=seed, **self._route_options)
        scores = None
        wait_outside_horizon = False
        if self._probability_trials is None:
            assessment = assess_route(simulation, spread, **options)
            route = assessment.route
            wait_outside_horizon = assessment.wait_outside_horizon
        else:
            candidate_scores = assess_destinations(
                simulation, spread, trials=self._probability_trials, speed_range=self._spread_speed_range,
                workers=self._probability_workers,
                require_reference_wait=previous is not None or require_reference_wait, **options,
            )
            choice = max(
                (score for score in candidate_scores if score and score.route_passes > 0),
                key=lambda score: (score.route_passes, -score.route.travel_minutes), default=None,
            )
            route = choice.route if choice else None
            by_index = dict(zip(candidates, candidate_scores, strict=True))
            scores = tuple(by_index.get(index) for index in range(len(self.destinations)))
        destination_index = self.destination_cells.index(route.cells[-1]) if route is not None else None
        return EvacuationLeg(
            minute, simulation.cell_for(simulation.current_position), route, destination_index,
            scores, previous_destination_index=previous, wait_outside_horizon=wait_outside_horizon,
            distance_km=route.distance_km(spread.cell_size_m) if route is not None else None,
        )
