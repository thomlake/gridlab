"""The authoritative world state (design §7).

``WorldState`` holds *only* serializable data. Derived structures (spatial index)
and runtime objects (rules, RNG engines, renderers) live outside it.
"""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from .entities import Entity, EntityId
from .geometry import Position

# JSON-compatible scalar/container value. ``Any`` in practice; named for intent.
JsonValue = Any


class EpisodeStatus(str, Enum):
    RUNNING = "running"
    TERMINATED = "terminated"
    TRUNCATED = "truncated"


class Cell(BaseModel):
    """Static terrain for a single tile (design §7.2)."""

    model_config = ConfigDict(frozen=True)

    terrain_type: str = "floor"
    properties: dict[str, JsonValue] = Field(default_factory=dict)

    @property
    def blocks_movement(self) -> bool:
        """Terrain blocking does not consume an entity slot (design §8.3)."""
        return bool(self.properties.get("blocking", self.terrain_type == "wall"))


class Grid(BaseModel):
    """Spatial topology and static tile information."""

    model_config = ConfigDict(frozen=True)

    width: int
    height: int
    cells: tuple[Cell, ...]

    def in_bounds(self, position: Position) -> bool:
        return 0 <= position.row < self.height and 0 <= position.col < self.width

    def cell_at(self, position: Position) -> Cell:
        if not self.in_bounds(position):
            raise IndexError(f"{position!r} is out of bounds")
        return self.cells[position.row * self.width + position.col]

    def positions(self):
        for row in range(self.height):
            for col in range(self.width):
                yield Position(row=row, col=col)


class GlobalState(BaseModel):
    """Namespaced global values not naturally attached to one entity."""

    values: dict[str, JsonValue] = Field(default_factory=dict)

    def get(self, key: str, default: JsonValue = None) -> JsonValue:
        return self.values.get(key, default)

    def set(self, key: str, value: JsonValue) -> None:
        self.values[key] = value


class RNGState(BaseModel):
    """Captured state of all named RNG substreams (design §20.1)."""

    seed: int
    streams: dict[str, list] = Field(default_factory=dict)


class WorldState(BaseModel):
    model_config = ConfigDict(validate_assignment=True)

    grid: Grid
    entities: dict[EntityId, Entity] = Field(default_factory=dict)
    globals: GlobalState = Field(default_factory=GlobalState)
    turn: int = 0
    phase_state: dict[str, JsonValue] = Field(default_factory=dict)
    rng_state: RNGState
    status: EpisodeStatus = EpisodeStatus.RUNNING

    # -- convenience accessors (never mutate through these outside a commit) --

    def entities_sorted(self) -> list[Entity]:
        return [self.entities[eid] for eid in sorted(self.entities)]

    def entities_with_tag(self, tag: str) -> list[Entity]:
        return [e for e in self.entities_sorted() if e.has_tag(tag)]

    def first_with_tag(self, tag: str) -> Entity | None:
        for entity in self.entities_sorted():
            if entity.has_tag(tag):
                return entity
        return None

    def deep_copy(self) -> "WorldState":
        return self.model_copy(deep=True)
