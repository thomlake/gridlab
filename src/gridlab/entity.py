"""Entities and the handful of components the kernel itself understands.

Mechanics define their own components in their own modules. Only ``Solid`` is
truly universal (the kernel enforces solid occupancy); ``Health`` lives here
because damage/death is shared by several unrelated mechanics and by goals.
"""

from dataclasses import dataclass, field

from gridlab.types import EntityId, Position


@dataclass
class Entity:
    id: EntityId
    position: Position | None
    components: dict[type, object] = field(default_factory=dict)

    def has(self, component_type: type) -> bool:
        return component_type in self.components

    def get[T](self, component_type: type[T]) -> T:
        # Fail loudly: asking for a component an entity lacks is a bug in the
        # caller, not a condition to paper over with a default.
        return self.components[component_type]  # type: ignore[return-value]

    def maybe[T](self, component_type: type[T]) -> T | None:
        return self.components.get(component_type)  # type: ignore[return-value]

    def set(self, component: object) -> None:
        self.components[type(component)] = component


@dataclass
class Kind:
    """An entity's type/identity name (e.g. "door", "key", "patrol").

    Purely descriptive: the kernel never interprets it. It exists so the level
    loader can stamp a recipe's identity onto an entity and the renderer can pick
    a glyph by type rather than by raw entity id.
    """

    name: str


@dataclass
class Solid:
    """Marks an entity as occupying its tile exclusively.

    The kernel guarantees at most one *enabled* solid per committed tile. A
    disabled solid (e.g. an opened door) no longer contends for space.
    """

    enabled: bool = True


@dataclass
class Health:
    current: int
    maximum: int

    @property
    def dead(self) -> bool:
        return self.current <= 0
