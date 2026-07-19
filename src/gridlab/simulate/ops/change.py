"""Changes: canonical state mutations.

A `Change` is the normalized vocabulary that downstream mechanics observe. The
key idea (design Part I) is that different behaviors (Move, Teleport, Swap, ...)
resolve to the *same* changes (`Relocate`), so reactions need not enumerate
every cause.

Changes are data only. Applying them lives in `state.apply_change` so that
commit and projected state share exactly one applier and cannot diverge.
"""

from dataclasses import dataclass

from gridlab.simulate.model.component import Component
from gridlab.simulate.model.entity import Entity
from gridlab.simulate.model.geometry import Position
from gridlab.simulate.model.ids import EntityId
from gridlab.simulate.ops.request import Request


class Change(Request):
    """Marker base class for canonical mutations.

    A change subclasses `Request` because the whitelisted ones (see
    `resolvers.py`) are submitted to resolution directly -- this is the
    `Request = Intent | DirectChange` model from the design. Being a `Request`
    only makes a change *type-eligible* to be submitted; whether it is actually
    accepted is decided by resolver registration, so unregistered changes like
    `Relocate` still cannot be requested.
    """

    pass


@dataclass(frozen=True)
class Relocate(Change):
    """Move an entity from one tile to another.

    Not directly requestable: only movement resolvers emit it, so gameplay
    mechanics cannot bypass Move/Teleport/Swap rules.
    """

    entity: EntityId
    source: Position
    destination: Position


@dataclass(frozen=True)
class SetComponent(Change):
    """Add or replace the component of its type on an entity."""

    entity: EntityId
    component: Component


@dataclass(frozen=True)
class AddComponent(Change):
    """Add a component whose type is not already present."""

    entity: EntityId
    component: Component


@dataclass(frozen=True)
class RemoveComponent(Change):
    """Remove the component of a given type from an entity."""

    entity: EntityId
    component_type: type[Component]


@dataclass(frozen=True)
class CreateEntity(Change):
    """Create a new entity with its initial components."""

    entity: Entity


@dataclass(frozen=True)
class DestroyEntity(Change):
    """Remove an entity and all of its components."""

    entity: EntityId


@dataclass(frozen=True)
class Damage(Change):
    """Reduce an entity's `Health.current` by `amount` (clamped at zero)."""

    entity: EntityId
    amount: int
