"""The primitive action space (design §6.1)."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict

from .geometry import CardinalDirection


class ActionType(str, Enum):
    MOVE_NORTH = "move_north"
    MOVE_SOUTH = "move_south"
    MOVE_EAST = "move_east"
    MOVE_WEST = "move_west"
    INTERACT = "interact"
    WAIT = "wait"

    @property
    def is_move(self) -> bool:
        return self in _MOVE_DIRECTIONS

    @property
    def direction(self) -> CardinalDirection | None:
        """The movement direction, or None for non-move actions."""
        return _MOVE_DIRECTIONS.get(self)


_MOVE_DIRECTIONS: dict[ActionType, CardinalDirection] = {
    ActionType.MOVE_NORTH: CardinalDirection.NORTH,
    ActionType.MOVE_SOUTH: CardinalDirection.SOUTH,
    ActionType.MOVE_EAST: CardinalDirection.EAST,
    ActionType.MOVE_WEST: CardinalDirection.WEST,
}


class Action(BaseModel):
    """A single primitive action submitted to ``Environment.step``."""

    model_config = ConfigDict(frozen=True)

    type: ActionType

    @classmethod
    def of(cls, action_type: ActionType) -> "Action":
        return cls(type=action_type)
