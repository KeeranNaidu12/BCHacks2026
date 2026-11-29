from collections.abc import Sequence
from dataclasses import dataclass

from simulation.wildfire_simulation import Cell, grid_directions


def _adjacent_cells(position: Cell) -> tuple[Cell, ...]:
    x, y = position
    return tuple((x + dx, y + dy) for dx, dy in grid_directions(1))


@dataclass(frozen=True)
class MCTSNode:
    """A traveller's grid cell and its candidate moves, not assessed for safety."""

    current_position: Cell
    possible_moves: tuple[Cell, ...]

    def __post_init__(self):
        moves = tuple(self.possible_moves)
        unique = set(moves)
        neighbours = set(_adjacent_cells(self.current_position))
        if len(moves) > len(neighbours):
            raise ValueError("An MCTS node can have at most eight moves.")
        if len(unique) != len(moves) or not unique.issubset(neighbours):
            raise ValueError("Moves must be distinct immediately adjacent grid cells.")
        object.__setattr__(self, "possible_moves", moves)

    @classmethod
    def for_cell(cls, position: Cell, allowed_moves: Sequence[Cell] | None = None) -> "MCTSNode":
        moves = _adjacent_cells(position) if allowed_moves is None else tuple(allowed_moves)
        return cls(position, moves)
