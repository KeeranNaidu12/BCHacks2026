from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from heapq import heapify, heappop, heappush
from math import cos, floor, gcd, hypot, inf, isfinite, radians, sin, sqrt
from types import MappingProxyType

from .config import GRID_CELL_SIZE_M, NEIGHBOR_RADIUS_CELLS


Coordinates = tuple[float, float]
Cell = tuple[int, int]
EARTH_RADIUS_KM = 6371


def local_offset_km(position: Coordinates, origin: Coordinates):
    """Approximate east and north offsets for nearby (longitude, latitude) pairs."""
    lon, lat = position
    origin_lon, origin_lat = origin
    if not (-180 <= lon <= 180 and -90 <= lat <= 90):
        raise ValueError("Positions must use (longitude, latitude) in decimal degrees.")
    return (
        EARTH_RADIUS_KM * cos(radians(origin_lat)) * radians(lon - origin_lon),
        EARTH_RADIUS_KM * radians(lat - origin_lat),
    )


@dataclass(frozen=True)
class SpreadResult:
    """Arrival estimates follow the input ignition order; None means not reached."""

    frames: tuple[tuple[float, frozenset[Cell]], ...]
    estimated_arrivals: tuple[datetime | None, ...]
    cell_size_m: float = GRID_CELL_SIZE_M
    first_arrival_hours: Mapping[Cell, float] = field(default_factory=dict)

    @property
    def estimated_arrival(self) -> datetime | None:
        return min((time for time in self.estimated_arrivals if time is not None), default=None)

    @property
    def total_burned_area_ha(self) -> float:
        return self._area_ha(self.frames[-1][1]) if self.frames else 0.0

    @property
    def burned_area_ha_by_hour(self) -> tuple[tuple[float, float], ...]:
        return tuple((hours, self._area_ha(cells)) for hours, cells in self.frames)

    def _area_ha(self, cells: frozenset[Cell]) -> float:
        return len(cells) * self.cell_size_m**2 / 10_000


@dataclass(frozen=True)
class WindEffect:
    """A steady downwind bearing and assumed multipliers of crosswind spread."""

    toward_degrees: float
    downwind_factor: float = 2.0
    upwind_factor: float = 2 / 3

    @classmethod
    def from_speed(cls, toward_degrees: float, speed_kmh: float) -> "WindEffect":
        """Convert a wind speed into bounded demo multipliers, not calibrated rates."""
        if not isfinite(speed_kmh) or speed_kmh < 0:
            raise ValueError("Wind speed must be finite and nonnegative (km/h).")
        reference_speed_kmh = 20
        effect = speed_kmh / (speed_kmh + reference_speed_kmh)
        return cls(toward_degrees, 1 + 2 * effect, 1 - 2 * effect / 3)

    def __post_init__(self):
        if not 0 <= self.toward_degrees < 360:
            raise ValueError("Wind bearing must be in [0, 360) degrees.")
        if not isfinite(self.downwind_factor) or self.downwind_factor < 1:
            raise ValueError("Downwind factor must be finite and at least 1.")
        if not 0 < self.upwind_factor <= 1:
            raise ValueError("Upwind factor must be greater than 0 and at most 1.")

    def multiplier(self, dx: int, dy: int) -> float:
        length = hypot(dx, dy)
        if not length:
            raise ValueError("A spread step must have a direction.")
        bearing = radians(self.toward_degrees)
        alignment = (dx * sin(bearing) + dy * cos(bearing)) / length
        alignment = max(-1.0, min(1.0, alignment))
        factor = self.downwind_factor if alignment >= 0 else self.upwind_factor
        return (1 - abs(alignment)) + factor * abs(alignment)


@dataclass(frozen=True)
class WildfireSimulation:
    """Simulate ignition points and arrival at a stationary target."""

    fire_points: Sequence[Coordinates]
    timestamp: datetime
    current_position: Coordinates
    hours: float = 12
    step_minutes: int = 15
    speed_m_per_hour: float = 200
    cell_size_m: float = GRID_CELL_SIZE_M
    ignition_times: Sequence[datetime] | None = None
    spread_speeds_m_per_hour: Sequence[float] | None = None
    wind: WindEffect | None = None
    neighbor_radius_cells: int = NEIGHBOR_RADIUS_CELLS

    def cell_for(self, position: Coordinates) -> Cell:
        """Map a longitude/latitude pair onto the simulation grid."""
        if not self.fire_points:
            raise ValueError("At least one ignition point is required.")
        _check_cell_size(self.cell_size_m)
        east, north = local_offset_km(position, self.fire_points[0])
        scale = 1000 / self.cell_size_m
        return floor(east * scale + 0.5), floor(north * scale + 0.5)

    def run(self) -> SpreadResult:
        if not self.fire_points:
            raise ValueError("At least one ignition point is required.")
        _check_settings(self.hours, self.step_minutes, self.speed_m_per_hour, self.cell_size_m)
        ignition_times = self.ignition_times
        if ignition_times is None:
            ignition_times = (self.timestamp,) * len(self.fire_points)
        if len(ignition_times) != len(self.fire_points):
            raise ValueError("Provide one ignition time per fire point.")
        speeds = self.spread_speeds_m_per_hour
        if speeds is None:
            speeds = (self.speed_m_per_hour,) * len(self.fire_points)
        if len(speeds) != len(self.fire_points):
            raise ValueError("Provide one spread speed per fire point.")
        if any(not isfinite(speed) or speed < 0 for speed in speeds):
            raise ValueError("Spread speeds must be finite and nonnegative.")

        scheduled = [
            ((time - self.timestamp).total_seconds() / 3600, *self.cell_for(point), speed)
            for point, time, speed in zip(self.fire_points, ignition_times, speeds, strict=True)
        ]
        if any(elapsed < 0 for elapsed, _, _, _ in scheduled):
            raise ValueError("Ignition times cannot precede the simulation timestamp.")

        target = self.cell_for(self.current_position)
        wind = self.wind
        if wind is not None and wind.downwind_factor == wind.upwind_factor == 1:
            wind = None
        steps = _grid_steps(self.cell_size_m, self.neighbor_radius_cells, wind)
        target_distances = (
            _reverse_target_distances(target, scheduled, steps, self.hours)
            if wind is not None or self.neighbor_radius_cells != 1 else None
        )
        arrivals = []
        for start, x, y, speed in scheduled:
            if target_distances is None:
                travel = _grid_travel_hours(target[0] - x, target[1] - y, self.cell_size_m, speed)
            elif (x, y) == target:
                travel = 0.0
            else:
                travel = target_distances.get((x, y), inf) / speed if speed else inf
            elapsed = start + travel
            arrivals.append(self.timestamp + timedelta(hours=elapsed) if elapsed <= self.hours else None)
        first_arrivals = {}
        frames = tuple(_grid_frames(self.hours, self.step_minutes, scheduled, steps, first_arrivals))
        return SpreadResult(
            frames, tuple(arrivals), self.cell_size_m, MappingProxyType(first_arrivals)
        )


def simulate_spread(
    hours=12,
    step_minutes=15,
    speed_m_per_hour=200,
    cell_size_m=GRID_CELL_SIZE_M,
    neighbor_radius_cells=NEIGHBOR_RADIUS_CELLS,
):
    """Yield elapsed hours and reached grid cells relative to the ignition cell."""
    _check_settings(hours, step_minutes, speed_m_per_hour, cell_size_m)
    yield from _grid_frames(
        hours, step_minutes, [(0.0, 0, 0, speed_m_per_hour)],
        _grid_steps(cell_size_m, neighbor_radius_cells, None),
    )


def _check_settings(hours, step_minutes, speed_m_per_hour, cell_size_m):
    if not isfinite(hours) or hours < 0 or not isfinite(speed_m_per_hour) or speed_m_per_hour < 0:
        raise ValueError("Duration and speed must be finite and nonnegative.")
    if not isinstance(step_minutes, int) or step_minutes <= 0:
        raise ValueError("Time step must be a positive integer number of minutes.")
    _check_cell_size(cell_size_m)


def _check_cell_size(cell_size_m):
    if not isfinite(cell_size_m) or cell_size_m <= 0:
        raise ValueError("Cell size must be finite and positive.")


def _grid_travel_hours(dx, dy, cell_size_m, speed):
    """Shortest travel time on the unobstructed eight-neighbor grid."""
    diagonal, long_side = sorted((abs(dx), abs(dy)))
    if not long_side:
        return 0.0
    if not speed:
        return inf
    distance = cell_size_m * (long_side - diagonal + sqrt(2) * diagonal)
    return distance / speed


def grid_directions(neighbor_radius_cells: int) -> tuple[Cell, ...]:
    """Return the shortest grid offset for each heading within the radius."""
    if type(neighbor_radius_cells) is not int or neighbor_radius_cells < 1:
        raise ValueError("Neighbour radius must be a positive integer number of cells.")
    offsets = range(-neighbor_radius_cells, neighbor_radius_cells + 1)
    return tuple(
        (dx, dy) for dx in offsets for dy in offsets if gcd(dx, dy) == 1
    )


def _grid_steps(cell_size_m, neighbor_radius_cells, wind):
    return [
        (dx, dy, cell_size_m * hypot(dx, dy) / (wind.multiplier(dx, dy) if wind else 1))
        for dx, dy in grid_directions(neighbor_radius_cells)
    ]


def _reverse_target_distances(target, scheduled, steps, hours):
    """Walk the edges backwards to get each source's effective distance to the target."""
    remaining = {(x, y) for start, x, y, speed in scheduled if speed and start <= hours}
    if not remaining:
        return {}
    limit = max((hours - start) * speed for start, _, _, speed in scheduled if speed and start <= hours)
    reverse_steps = [(-dx, -dy, distance) for dx, dy, distance in steps]
    distances = {}
    for distance, cell in _grid_arrivals([(0.0, *target, 1.0)], reverse_steps):
        if distance > limit:
            break
        if cell in remaining:
            distances[cell] = distance
            remaining.remove(cell)
            if not remaining:
                break
    return distances


def _grid_arrivals(scheduled_ignitions, steps):
    """Keep a front per speed; a faster front may overtake an earlier one."""
    neighbor_travel = {
        speed: [(dx, dy, distance / speed) for dx, dy, distance in steps] if speed else []
        for speed in {seed[3] for seed in scheduled_ignitions}
    }
    frontier = list(scheduled_ignitions)
    heapify(frontier)
    settled = set()
    while frontier:
        arrival, x, y, speed = heappop(frontier)
        state = (x, y, speed)
        if state in settled:
            continue
        settled.add(state)
        yield arrival, (x, y)
        for dx, dy, travel_hours in neighbor_travel[speed]:
            neighbor = (x + dx, y + dy, speed)
            if neighbor not in settled:
                heappush(frontier, (arrival + travel_hours, *neighbor))


def _grid_frames(hours, step_minutes, scheduled_ignitions, steps, first_arrivals=None):
    arrivals = _grid_arrivals(scheduled_ignitions, steps)
    next_arrival = next(arrivals, None)
    reached = set()
    snapshot = frozenset()
    end_minute = hours * 60
    frame_minutes = list(range(0, int(end_minute) + 1, step_minutes))
    if frame_minutes[-1] != end_minute:
        frame_minutes.append(end_minute)
    for minute in frame_minutes:
        elapsed_hours = minute / 60
        while next_arrival is not None and next_arrival[0] <= elapsed_hours:
            arrival, cell = next_arrival
            if cell not in reached:
                reached.add(cell)
                if first_arrivals is not None:
                    first_arrivals[cell] = arrival
            next_arrival = next(arrivals, None)
        if len(snapshot) != len(reached):
            snapshot = frozenset(reached)
        yield elapsed_hours, snapshot
