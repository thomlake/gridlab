"""Concrete component types.

Each component is a frozen, data-only dataclass. Mechanics interpret these:
movement reads `Position`/`Solid`, pushing reads `CanPush`/`Pushable`, locks
read `Door`/`Key`/`Inventory`, and so on. Nothing here contains behavior.

`Position` lives in `geometry` (it is both coordinate and component) and is
re-exported here so callers have one import site for components.
"""

from dataclasses import dataclass

from gridlab.simulate.model.component import Component
from gridlab.simulate.model.geometry import Position
from gridlab.simulate.model.ids import EntityId

__all__ = [
    "Position",
    "Solid",
    "Pushable",
    "CanPush",
    "Disabled",
    "Health",
    "Hazard",
    "Key",
    "Door",
    "Inventory",
    "Patrol",
    "Mirror",
    "PressurePlate",
    "Goal",
    "Actor",
    "Player",
    "TurnNumber",
    "RemainingMoves",
    "PuzzlePhase",
]


# --- Spatial / physical -------------------------------------------------------


@dataclass(frozen=True)
class Solid(Component):
    """Occupies its tile exclusively (subject to the one-solid invariant)."""

    pass


@dataclass(frozen=True)
class Pushable(Component):
    """May be pushed by an entity with `CanPush`."""

    pass


@dataclass(frozen=True)
class CanPush(Component):
    """May push `Pushable` entities while moving."""

    pass


@dataclass(frozen=True)
class Disabled(Component):
    """Entity is present but inert: it does not count as an enabled solid.

    Disabling rather than destroying lets doors, switches, etc. toggle
    occupancy without create/destroy churn.
    """

    pass


# --- Combat -------------------------------------------------------------------


@dataclass(frozen=True)
class Health(Component):
    """Current and maximum hit points. Reaching zero triggers death."""

    current: int
    maximum: int


@dataclass(frozen=True)
class Hazard(Component):
    """Deals `damage` to any entity with `Health` sharing its tile."""

    damage: int = 1


# --- Locks --------------------------------------------------------------------


@dataclass(frozen=True)
class Key(Component):
    """A key identified by `key_id`; opens doors with the same id."""

    key_id: str


@dataclass(frozen=True)
class Door(Component):
    """A door opened by a key with matching `key_id`.

    A closed door is expected to also carry `Solid`; opening it removes the
    barrier (handled by the `Open`/`Use` resolver).
    """

    key_id: str
    open: bool = False


@dataclass(frozen=True)
class Inventory(Component):
    """Entity ids currently carried by the owner."""

    items: tuple[EntityId, ...] = ()


# --- Enemies / linked objects -------------------------------------------------


@dataclass(frozen=True)
class Patrol(Component):
    """A fixed patrol path: a closed loop of orthogonally adjacent tiles.

    The controller derives the next step from the actor's current position, so
    consecutive tiles (including the wrap from last back to first) must be
    adjacent or the wrapping move is rejected.
    """

    path: tuple[Position, ...] = ()


@dataclass(frozen=True)
class Mirror(Component):
    """Mirrors the movement of `target`, reflected through the origin."""

    target: EntityId


# --- Puzzle logic -------------------------------------------------------------


@dataclass(frozen=True)
class PressurePlate(Component):
    """A plate that is `active` while a qualifying entity stands on it."""

    active: bool = False


@dataclass(frozen=True)
class Goal(Component):
    """A goal tile; `group` lets multiple goals form a set to be filled."""

    group: str = "default"


# --- Scheduling ---------------------------------------------------------------


@dataclass(frozen=True)
class Actor(Component):
    """Marks an entity the scheduler activates each turn.

    `initiative` gives deterministic ordering; `controller` names the registered
    controller that produces this actor's request.
    """

    controller: str
    initiative: int = 0


@dataclass(frozen=True)
class Player(Component):
    """Marks the player-controlled entity (for outcome/observation rules)."""

    pass


# --- World-level state (stored on the WORLD entity) ---------------------------


@dataclass(frozen=True)
class TurnNumber(Component):
    """The current turn count."""

    value: int = 0


@dataclass(frozen=True)
class RemainingMoves(Component):
    """A move budget; the game fails when it reaches zero, if present."""

    value: int = 0


@dataclass(frozen=True)
class PuzzlePhase(Component):
    """A coarse phase label for puzzle state machines."""

    phase: str = "active"
