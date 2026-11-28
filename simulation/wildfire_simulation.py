from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from heapq import heapify, heappop, heappush
from math import cos, floor, inf, isfinite, radians, sqrt


Coordinates = tuple[float, float]
Cell = tuple[int, int]


def local_offset_km(position: Coordinates, origin: Coordinates):
    """Approximate east and north offsets for nearby (longitude, latitude) pairs."""
    lon, lat = position
    origin_lon, origin_lat = origin
    if not (-180 <= lon <= 180 and -90 <= lat <= 90):
        raise ValueError("Positions must use (longitude, latitude) in decimal degrees.")
    return (
        6371 * cos(radians(origin_lat)) * radians(lon - origin_lon),
        6371 * radians(lat - origin_lat),
    )


@dataclass(frozen=True)
class SpreadResult:
    """Arrival estimates follow the input ignition order; None means not reached."""

    frames: tuple[tuple[float, frozenset[Cell]], ...]
    estimated_arrivals: tuple[datetime | None, ...]

    @property
    def estimated_arrival(self) -> datetime | None:
        return min((time for time in self.estimated_arrivals if time is not None), default=None)


@dataclass(frozen=True)
class WildfireSimulation:
    """Simulate ignition points and arrival at a stationary target."""

    fire_points: Sequence[Coordinates]
    timestamp: datetime
    current_position: Coordinates
    hours: float = 12
    step_minutes: int = 15
    speed_m_per_hour: float = 200
    cell_size_m: float = 100
    ignition_times: Sequence[datetime] | None = None
    spread_speeds_m_per_hour: Sequence[float] | None = None

    def run(self) -> SpreadResult:
        if not self.fire_points:
            raise ValueError("At least one ignition point is required.")
        _check_settings(self.hours, self.step_minutes, self.speed_m_per_hour, self.cell_size_m)
        origin = self.fire_points[0]
        scale = 1000 / self.cell_size_m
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

        def to_cell(position):
            east, north = local_offset_km(position, origin)
            return floor(east * scale + 0.5), floor(north * scale + 0.5)

        scheduled = [
            ((time - self.timestamp).total_seconds() / 3600, *to_cell(point), speed)
            for point, time, speed in zip(self.fire_points, ignition_times, speeds, strict=True)
        ]
        if any(elapsed < 0 for elapsed, _, _, _ in scheduled):
            raise ValueError("Ignition times cannot precede the simulation timestamp.")

        target = to_cell(self.current_position)
        arrivals = []
        for start, x, y, speed in scheduled:
            travel = _grid_travel_hours(target[0] - x, target[1] - y, self.cell_size_m, speed)
            elapsed = start + travel
            arrivals.append(self.timestamp + timedelta(hours=elapsed) if elapsed <= self.hours else None)
        frames = tuple(_grid_frames(self.hours, self.step_minutes, self.cell_size_m, scheduled))
        return SpreadResult(frames, tuple(arrivals))


def simulate_spread(hours=12, step_minutes=15, speed_m_per_hour=200, cell_size_m=100):
    """Yield elapsed hours and reached grid cells relative to the ignition cell."""
    _check_settings(hours, step_minutes, speed_m_per_hour, cell_size_m)
    yield from _grid_frames(hours, step_minutes, cell_size_m, [(0.0, 0, 0, speed_m_per_hour)])


def _check_settings(hours, step_minutes, speed_m_per_hour, cell_size_m):
    if not isfinite(hours) or hours < 0 or not isfinite(speed_m_per_hour) or speed_m_per_hour < 0:
        raise ValueError("Duration and speed must be finite and nonnegative.")
    if not isinstance(step_minutes, int) or step_minutes <= 0:
        raise ValueError("Time step must be a positive integer number of minutes.")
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


def _grid_frames(hours, step_minutes, cell_size_m, scheduled_ignitions):
    """Keep a front per speed; a faster front may overtake an earlier one."""
    neighbor_travel = {
        speed: [
            (dx, dy, _grid_travel_hours(dx, dy, cell_size_m, speed))
            for dx in (-1, 0, 1)
            for dy in (-1, 0, 1)
            if (dx or dy) and speed
        ]
        for speed in {seed[3] for seed in scheduled_ignitions}
    }
    frontier = list(scheduled_ignitions)
    heapify(frontier)
    reached = set()
    settled = set()
    snapshot = frozenset()
    end_minute = hours * 60
    frame_minutes = list(range(0, int(end_minute) + 1, step_minutes))
    if frame_minutes[-1] != end_minute:
        frame_minutes.append(end_minute)
    for minute in frame_minutes:
        elapsed_hours = minute / 60
        while frontier and frontier[0][0] <= elapsed_hours:
            arrival, x, y, speed = heappop(frontier)
            state = (x, y, speed)
            if state in settled:
                continue
            settled.add(state)
            reached.add((x, y))
            for dx, dy, travel_hours in neighbor_travel[speed]:
                neighbor = (x + dx, y + dy, speed)
                if neighbor not in settled:
                    heappush(frontier, (arrival + travel_hours, *neighbor))
        if len(snapshot) != len(reached):
            snapshot = frozenset(reached)
        yield elapsed_hours, snapshot
