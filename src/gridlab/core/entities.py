"""Entities and the derived spatial index (design §7.3, §8, §24.1).

Entities are the authoritative, serializable objects. The spatial index is a
*derived* view built on demand from the entity set, never stored in world state
(design §7.1). At the target scale (tens of entities) rebuilding is cheap and
removes an entire class of index-desync bugs; incremental maintenance is a later
optimization.
"""

from __future__ import annotations

from typing import Iterable

from pydantic import BaseModel, ConfigDict, Field, field_serializer

from .components import AnyComponent, Blocking
from .errors import InvariantViolation
from .geometry import Position

EntityId = int


class Entity(BaseModel):
    """An individually addressable object."""

    model_config = ConfigDict(validate_assignment=True)

    id: EntityId
    kind: str
    position: Position | None = None
    components: dict[str, AnyComponent] = Field(default_factory=dict)
    tags: frozenset[str] = Field(default_factory=frozenset)
    # Static presentation metadata (a single glyph). Not authoritative for any
    # mechanic; renderers may still override based on component state.
    glyph: str | None = None

    @field_serializer("tags")
    def _serialize_tags(self, tags: frozenset[str]) -> list[str]:
        # Sorted for canonical, deterministic serialization / hashing.
        return sorted(tags)

    def has_tag(self, tag: str) -> bool:
        return tag in self.tags

    def get(self, kind: str) -> AnyComponent | None:
        return self.components.get(kind)

    def has(self, kind: str) -> bool:
        return kind in self.components

    @property
    def is_solid(self) -> bool:
        comp = self.components.get("Blocking")
        return isinstance(comp, Blocking) and comp.enabled


class SpatialIndex:
    """A derived cell->occupants view.

    Enforces the committed-state invariant that at most one solid entity may
    occupy a tile (design §8.1).
    """

    def __init__(self) -> None:
        self._solid: dict[Position, EntityId] = {}
        self._nonblocking: dict[Position, list[EntityId]] = {}

    @classmethod
    def build(cls, entities: Iterable[Entity], *, validate: bool = True) -> "SpatialIndex":
        index = cls()
        # Deterministic insertion order: sort by id.
        for entity in sorted(entities, key=lambda e: e.id):
            if entity.position is None:
                continue
            if entity.is_solid:
                existing = index._solid.get(entity.position)
                if existing is not None and validate:
                    raise InvariantViolation(
                        f"two solid entities on {entity.position!r}: "
                        f"{existing} and {entity.id}"
                    )
                index._solid[entity.position] = entity.id
            else:
                index._nonblocking.setdefault(entity.position, []).append(entity.id)
        return index

    def solid_at(self, position: Position) -> EntityId | None:
        return self._solid.get(position)

    def has_solid(self, position: Position) -> bool:
        return position in self._solid

    def nonblocking_at(self, position: Position) -> tuple[EntityId, ...]:
        return tuple(self._nonblocking.get(position, ()))

    def occupants_at(self, position: Position) -> tuple[EntityId, ...]:
        result: list[EntityId] = []
        solid = self._solid.get(position)
        if solid is not None:
            result.append(solid)
        result.extend(self._nonblocking.get(position, ()))
        return tuple(result)
