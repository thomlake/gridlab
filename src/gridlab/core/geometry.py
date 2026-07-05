"""Spatial primitives: positions and cardinal directions.

Everything is integer-valued and exact — no floating point — per the determinism
requirements (design §20.4).
"""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict


class CardinalDirection(str, Enum):
    NORTH = "north"
    SOUTH = "south"
    EAST = "east"
    WEST = "west"

    @property
    def delta(self) -> tuple[int, int]:
        """(d_row, d_col) for this direction. North decreases row."""
        return _DELTAS[self]

    def opposite(self) -> "CardinalDirection":
        return _OPPOSITES[self]


_DELTAS: dict[CardinalDirection, tuple[int, int]] = {
    CardinalDirection.NORTH: (-1, 0),
    CardinalDirection.SOUTH: (1, 0),
    CardinalDirection.EAST: (0, 1),
    CardinalDirection.WEST: (0, -1),
}

_OPPOSITES: dict[CardinalDirection, CardinalDirection] = {
    CardinalDirection.NORTH: CardinalDirection.SOUTH,
    CardinalDirection.SOUTH: CardinalDirection.NORTH,
    CardinalDirection.EAST: CardinalDirection.WEST,
    CardinalDirection.WEST: CardinalDirection.EAST,
}


class Position(BaseModel):
    """An immutable, hashable grid coordinate."""

    model_config = ConfigDict(frozen=True)

    row: int
    col: int

    def step(self, direction: CardinalDirection) -> "Position":
        d_row, d_col = direction.delta
        return Position(row=self.row + d_row, col=self.col + d_col)

    def manhattan(self, other: "Position") -> int:
        return abs(self.row - other.row) + abs(self.col - other.col)

    def chebyshev(self, other: "Position") -> int:
        return max(abs(self.row - other.row), abs(self.col - other.col))
