from datetime import datetime, timedelta, timezone
from math import cos, degrees, hypot, radians

from .config import GRID_CELL_SIZE_M
from .evacuation_planner import EvacuationPlanner
from .wildfire_simulation import EARTH_RADIUS_KM, Coordinates, WildfireSimulation, local_offset_km


def _read_point(value, label: str) -> Coordinates:
    if isinstance(value, list) and len(value) == 2 and all(type(item) in (int, float) for item in value):
        lon, lat = value
        if -179 <= lon <= 179 and -84 <= lat <= 84:
            return lon, lat
    raise ValueError(f"{label} must be a supported [longitude, latitude] pair.")


def _offset(origin: Coordinates, east_km: float, north_km: float) -> Coordinates:
    lon, lat = origin
    return (
        lon + degrees(east_km / (EARTH_RADIUS_KM * cos(radians(lat)))),
        lat + degrees(north_km / EARTH_RADIUS_KM),
    )


def training_replay(payload: object) -> dict:
    """Run a bounded synthetic scenario and convert the planner grid to GeoJSON."""
    if not isinstance(payload, dict):
        raise ValueError("Provide a starting location and designated evacuation spot.")
    start = _read_point(payload.get("start"), "Starting location")
    destination = _read_point(payload.get("destination"), "Designated evacuation spot")
    distance_km = hypot(*local_offset_km(destination, start))
    if distance_km > 10:
        raise ValueError("Choose a designated spot within 10 km for this training replay.")

    cell_km = max(GRID_CELL_SIZE_M / 1000, distance_km / 16)
    fires = tuple(_offset(start, x * cell_km, y * cell_km) for x, y in ((-8, 5), (-6, -8), (10, 7)))
    timestamp = datetime(2026, 7, 18, 16, tzinfo=timezone.utc)
    wildfire = WildfireSimulation(
        fire_points=fires,
        timestamp=timestamp,
        current_position=start,
        hours=6,
        step_minutes=60,
        cell_size_m=cell_km * 1000,
        ignition_times=tuple(timestamp + timedelta(minutes=minute) for minute in (0, 20, 40)),
        spread_speeds_m_per_hour=(180, 220, 260),
    )
    if wildfire.cell_for(start) == wildfire.cell_for(destination):
        raise ValueError("Choose a designated spot farther from the starting location.")

    spread = wildfire.run()
    route = EvacuationPlanner(wildfire, [destination], seed=42).plan(spread=spread)[0].route

    def coordinates(x, y):
        return tuple(round(value, 6) for value in _offset(fires[0], x * cell_km, y * cell_km))

    corners = ((-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5), (-0.5, -0.5))
    return {
        "start": start,
        "destination": destination,
        "ignitions": fires,
        "durationMinutes": wildfire.hours * 60,
        "route": {"type": "LineString", "coordinates": [coordinates(*cell) for cell in route.cells]} if route else None,
        "travelMinutes": route.travel_minutes if route else None,
        "fireCells": [
            {
                "arrivalMinute": hours * 60,
                "geometry": {"type": "Polygon", "coordinates": [[coordinates(x + dx, y + dy) for dx, dy in corners]]},
            }
            for (x, y), hours in spread.first_arrival_hours.items()
        ],
    }
