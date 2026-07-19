"""Entities.

An entity is an id plus a set of components, one per component type. Storing
components in a `dict[type, Component]` (rather than a bag) makes the "one
component per type" rule structural and matches every access pattern, which is
type-keyed (`get(Position)`, `SetComponent`, ...).
"""

from dataclasses import dataclass, field
from typing import TypeVar

from gridlab.simulate.model.component import Component
from gridlab.simulate.model.ids import EntityId

C = TypeVar("C", bound=Component)


@dataclass
class Entity:
    """A game object: a stable id and its type-keyed components."""

    id: EntityId
    components: dict[type[Component], Component] = field(default_factory=dict)

    @staticmethod
    def create(id: EntityId, *components: Component) -> "Entity":
        """Build an entity from a positional list of components.

        Raises on a duplicate component type -- silently dropping one would hide
        an authoring bug.
        """

        by_type: dict[type[Component], Component] = {}

        for component in components:
            component_type = type(component)

            if component_type in by_type:
                raise ValueError(
                    f"duplicate component {component_type.__name__} on {id.value}"
                )

            by_type[component_type] = component

        return Entity(id=id, components=by_type)

    def get(self, component_type: type[C]) -> C | None:
        """Return the component of the given type, or None."""

        # The dict is keyed by exact type, so the cast is sound.
        return self.components.get(component_type)  # type: ignore[return-value]

    def has(self, component_type: type[Component]) -> bool:
        return component_type in self.components

    def copy(self) -> "Entity":
        """A shallow copy safe to mutate independently.

        Components are immutable, so only the container needs copying.
        """

        return Entity(id=self.id, components=dict(self.components))
