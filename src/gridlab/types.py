"""Fundamental value types shared across the kernel and mechanics.

Coordinates use screen conventions: x grows east, y grows south. Keeping this
explicit here means every mechanic agrees on what "north" means without a
per-mechanic convention.
"""

from dataclasses import dataclass
from enum import Enum, auto

# Stable identities. Kept as plain ints so spatial indices and traces stay
# trivially serializable and comparable for deterministic ordering.
type EntityId = int
type ProposalId = int

# The subset of Python values we allow in serializable world globals and in
# recorded component changes. Anything hidden or mechanic-private stays in
# typed components instead.
type JsonValue = None | bool | int | float | str | list["JsonValue"] | dict[str, "JsonValue"]


@dataclass(frozen=True)
class Position:
    x: int
    y: int

    def step(self, direction: "Direction") -> "Position":
        dx, dy = direction.delta
        return Position(self.x + dx, self.y + dy)


class Direction(Enum):
    NORTH = auto()
    SOUTH = auto()
    EAST = auto()
    WEST = auto()

    @property
    def delta(self) -> tuple[int, int]:
        return _DIRECTION_DELTAS[self]

    @property
    def opposite(self) -> "Direction":
        return _DIRECTION_OPPOSITES[self]

    def mirrored(self, axis: "Axis") -> "Direction":
        """Reflect this direction across ``axis``.

        A HORIZONTAL mirror line runs east-west, so it swaps north and south
        while leaving east/west unchanged; a VERTICAL line does the reverse.
        """
        return _DIRECTION_MIRRORS[axis][self]


_DIRECTION_DELTAS: dict[Direction, tuple[int, int]] = {
    Direction.NORTH: (0, -1),
    Direction.SOUTH: (0, 1),
    Direction.EAST: (1, 0),
    Direction.WEST: (-1, 0),
}

_DIRECTION_OPPOSITES: dict[Direction, Direction] = {
    Direction.NORTH: Direction.SOUTH,
    Direction.SOUTH: Direction.NORTH,
    Direction.EAST: Direction.WEST,
    Direction.WEST: Direction.EAST,
}


class Axis(Enum):
    HORIZONTAL = auto()
    VERTICAL = auto()


_DIRECTION_MIRRORS: dict[Axis, dict[Direction, Direction]] = {
    Axis.HORIZONTAL: {
        Direction.NORTH: Direction.SOUTH,
        Direction.SOUTH: Direction.NORTH,
        Direction.EAST: Direction.EAST,
        Direction.WEST: Direction.WEST,
    },
    Axis.VERTICAL: {
        Direction.NORTH: Direction.NORTH,
        Direction.SOUTH: Direction.SOUTH,
        Direction.EAST: Direction.WEST,
        Direction.WEST: Direction.EAST,
    },
}


class Action(Enum):
    """The complete primitive action space exposed to the external agent."""

    MOVE_NORTH = auto()
    MOVE_SOUTH = auto()
    MOVE_EAST = auto()
    MOVE_WEST = auto()
    INTERACT = auto()
    WAIT = auto()


# WorldAction is the internal, structured form of an attempted action. Every
# actor (player, enemy, reactive follow-up) uses these, so there is a single
# expansion path rather than separate player/world vocabularies.
@dataclass(frozen=True)
class Move:
    direction: Direction


@dataclass(frozen=True)
class Interact:
    """Interact with the actor's own tile (underfoot). No direction: the
    action space stays small and stateless. Directional interaction is
    deliberately deferred until a mechanic needs it."""


@dataclass(frozen=True)
class Wait:
    pass


type WorldAction = Move | Interact | Wait


_ACTION_TO_WORLD: dict[Action, WorldAction] = {
    Action.MOVE_NORTH: Move(Direction.NORTH),
    Action.MOVE_SOUTH: Move(Direction.SOUTH),
    Action.MOVE_EAST: Move(Direction.EAST),
    Action.MOVE_WEST: Move(Direction.WEST),
    Action.INTERACT: Interact(),
    Action.WAIT: Wait(),
}


def to_world_action(action: Action) -> WorldAction:
    """Map an external primitive ``Action`` to its internal ``WorldAction``."""
    return _ACTION_TO_WORLD[action]


class FailureReason(Enum):
    BLOCKED_BY_TERRAIN = auto()
    BLOCKED_BY_ENTITY = auto()
    DESTINATION_CONFLICT = auto()
    SWAP_CONFLICT = auto()
    INVALID_EFFECT = auto()
    INVALID_PROPOSAL = auto()
