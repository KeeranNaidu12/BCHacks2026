from collections.abc import Sequence
from dataclasses import dataclass, field
from math import cos, degrees, radians
from random import Random

from simulation.wildfire_simulation import Cell, Coordinates, EARTH_RADIUS_KM, WildfireSimulation
from .mcts_node import MCTSNode


@dataclass(frozen=True, kw_only=True)
class EvacuationSimulation(WildfireSimulation):
    """Add designated training destinations without changing the spread model."""

    safe_zone: Coordinates | None = None
    safe_zones: Sequence[Coordinates] = ()
    destination_cells: tuple[Cell, ...] = field(init=False)

    def __post_init__(self):
        if self.safe_zone is not None and self.safe_zones:
            raise ValueError("Use safe_zone or safe_zones, not both.")
        coordinates = (self.safe_zone,) if self.safe_zone is not None else self.safe_zones
        if not coordinates:
            raise ValueError("At least one training destination is required.")
        cells = tuple(self.cell_for(position) for position in coordinates)
        if len(set(cells)) != len(cells):
            raise ValueError("Training destinations must map to distinct grid cells.")
        object.__setattr__(self, "destination_cells", cells)

    @property
    def destination_cell(self) -> Cell:
        """Return the first destination for a single-destination caller."""
        return self.destination_cells[0]

    def is_goal(self, cell: Cell) -> bool:
        return cell in self.destination_cells

    def node_at(self, cell: Cell, allowed_moves: Sequence[Cell] | None = None) -> MCTSNode:
        return MCTSNode.for_cell(cell, () if self.is_goal(cell) else allowed_moves)

    def initial_node(self) -> MCTSNode:
        return self.node_at(self.cell_for(self.current_position))


def fill_destinations(
    simulation: WildfireSimulation,
    count: int,
    specified: Sequence[Coordinates | None],
    rng: Random,
) -> tuple[Coordinates, ...]:
    """Fill missing slots with distinct fictional destinations near the traveller."""
    if type(count) is not int or count < 1:
        raise ValueError("Evacuation count must be a positive integer.")
    if len(specified) > count:
        raise ValueError("More destination coordinates than requested destinations.")
    slots = [*specified, *([None] * (count - len(specified)))]
    used = [simulation.cell_for(position) for position in slots if position is not None]
    if len(set(used)) != len(used):
        raise ValueError("Training destinations must map to distinct grid cells.")
    missing = slots.count(None)
    if not missing:
        return tuple(position for position in slots if position is not None)

    start_x, start_y = simulation.cell_for(simulation.current_position)
    excluded = set(used) | {simulation.cell_for(point) for point in simulation.fire_points}
    lon, lat = simulation.fire_points[0]
    cell_km = simulation.cell_size_m / 1000
    lon_degrees = degrees(cell_km / (EARTH_RADIUS_KM * cos(radians(lat))))
    lat_degrees = degrees(cell_km / EARTH_RADIUS_KM)
    min_offset, max_offset = 4, 12
    offsets = range(-max_offset, max_offset + 1)
    candidates = []
    for dx in offsets:
        for dy in offsets:
            cell = start_x + dx, start_y + dy
            if max(abs(dx), abs(dy)) < min_offset or cell in excluded:
                continue
            position = lon + cell[0] * lon_degrees, lat + cell[1] * lat_degrees
            if -180 <= position[0] <= 180 and -90 <= position[1] <= 90:
                candidates.append(position)
    if len(candidates) < missing:
        raise ValueError(f"Only {len(candidates)} random destination cells are available.")
    generated = iter(rng.sample(candidates, missing))
    return tuple(next(generated) if position is None else position for position in slots)
