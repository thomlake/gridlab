"""Projected state: committed state plus proposed changes.

`ProjectedState` is the read-only view resolvers query while a transaction is
being built. V1 implements it by copying the state and applying proposed changes
to the copy. It is kept separate from `State` so an overlay implementation can
replace it later without touching resolvers.
"""

from typing import TypeVar

from gridlab.simulate.model.component import Component
from gridlab.simulate.model.geometry import Position
from gridlab.simulate.model.ids import EntityId
from gridlab.simulate.model.state import State
from gridlab.simulate.ops.apply import apply_change
from gridlab.simulate.ops.change import Change

C = TypeVar("C", bound=Component)


class ProjectedState:
    """A StateView over committed state plus the changes proposed so far."""

    def __init__(self, source: State):
        self._state = source.copy()

    def apply(self, change: Change) -> None:
        apply_change(self._state, change)

    def exists(self, entity: EntityId) -> bool:
        return self._state.exists(entity)

    def get_component(
        self, entity: EntityId, component_type: type[C]
    ) -> C | None:
        return self._state.get_component(entity, component_type)

    def has_component(
        self, entity: EntityId, component_type: type[Component]
    ) -> bool:
        return self._state.has_component(entity, component_type)

    def position_of(self, entity: EntityId) -> Position | None:
        return self._state.position_of(entity)

    def entities_at(self, position: Position) -> tuple[EntityId, ...]:
        return self._state.entities_at(position)
