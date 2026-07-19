"""Requests: attempted behavior submitted to resolution.

A `Request` is anything resolution accepts. It is either an `Intent` (needs
game-rule interpretation) or a directly requestable `Change` (already canonical;
see `change.py`). Reactions, controllers, and scripts all produce requests.

Intents are separated from changes only when resolution adds meaningful
semantics -- so Move/Teleport/Swap exist as intents, but there is no
`SetComponentIntent`.
"""

from dataclasses import dataclass

from gridlab.simulate.model.geometry import Position
from gridlab.simulate.model.ids import EntityId


class Request:
    """Marker base class for anything submitted to resolution."""

    pass


class Intent(Request):
    """A request whose meaning depends on game rules."""

    pass


@dataclass(frozen=True)
class Move(Intent):
    """Ordinary adjacent movement, with pushing and door entry."""

    entity: EntityId
    destination: Position


@dataclass(frozen=True)
class Teleport(Intent):
    """Relocation that ignores traversal but may restrict the destination."""

    entity: EntityId
    destination: Position


@dataclass(frozen=True)
class Swap(Intent):
    """Atomically exchange the positions of two entities."""

    first: EntityId
    second: EntityId


@dataclass(frozen=True)
class Wait(Intent):
    """Do nothing this activation (resolves to an empty transaction)."""

    entity: EntityId


@dataclass(frozen=True)
class Attack(Intent):
    """Deal damage to an adjacent target that has Health."""

    attacker: EntityId
    target: EntityId


@dataclass(frozen=True)
class Open(Intent):
    """Open a door using a matching key from the opener's inventory."""

    opener: EntityId
    door: EntityId


@dataclass(frozen=True)
class Pickup(Intent):
    """Pick up an item sharing the entity's tile into its inventory."""

    entity: EntityId
    item: EntityId


@dataclass(frozen=True)
class Drop(Intent):
    """Drop a carried item onto the entity's tile."""

    entity: EntityId
    item: EntityId
