"""Grid geometry.

`Position` does double duty: it is the coordinate value used throughout the
engine (in `Relocate`, spatial queries, deltas) *and* the component that marks
an entity's location on the grid. Making it a `Component` means occupancy is
expressed in the same data model as every other capability.

`Offset` is a separate delta type so that position arithmetic is well typed:
subtracting two positions yields an `Offset`, and adding an `Offset` to a
`Position` yields a `Position`.
"""

from dataclasses import dataclass

from gridlab.simulate.model.component import Component


@dataclass(frozen=True, order=True)
class Offset:
    """A displacement between two positions."""

    dx: int
    dy: int

    def __neg__(self) -> "Offset":
        return Offset(-self.dx, -self.dy)

    def manhattan(self) -> int:
        return abs(self.dx) + abs(self.dy)


@dataclass(frozen=True, order=True)
class Position(Component):
    """A grid coordinate; also the component marking an entity's location."""

    x: int
    y: int

    def __add__(self, offset: Offset) -> "Position":
        return Position(self.x + offset.dx, self.y + offset.dy)

    def __sub__(self, other: "Position") -> Offset:
        return Offset(self.x - other.x, self.y - other.y)


# Cardinal movement offsets, useful for controllers and tests.
NORTH = Offset(0, -1)
SOUTH = Offset(0, 1)
EAST = Offset(1, 0)
WEST = Offset(-1, 0)

CARDINALS = (NORTH, SOUTH, EAST, WEST)


def are_adjacent(a: Position, b: Position) -> bool:
    """True if ``a`` and ``b`` are orthogonally adjacent (one step apart)."""

    return (a - b).manhattan() == 1


def reflect(offset: Offset) -> Offset:
    """Reflect a displacement through the origin (point mirror).

    Used by mirror mechanics: a mirror moves opposite to the entity it tracks.
    A dedicated function keeps the reflection rule in one place so immediate
    mirror objects and scheduled mirror enemies stay consistent.
    """

    return -offset
