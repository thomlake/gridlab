"""Authoritative world state, its derived spatial indices, and a read-only view.

The spatial indices are *derived* from entity positions and ``Solid`` state.
Rather than patch them incrementally (which is fragile the moment a mover lands
on a still-solid tile before its disable effect applies), the engine rebuilds
them in one O(n) pass after every mutation batch. That rebuild is also where the
universal solid-occupancy invariant is enforced.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field

from gridlab.entity import Entity, Solid
from gridlab.types import EntityId, JsonValue, Position


@dataclass(frozen=True)
class TerrainCell:
    kind: str
    blocks_movement: bool


# Convenience constants for hand-authored levels and tests.
FLOOR = TerrainCell("floor", blocks_movement=False)
WALL = TerrainCell("wall", blocks_movement=True)


def make_terrain(
    width: int, height: int, walls: Iterable[Position] = ()
) -> list[TerrainCell]:
    """Build a row-major terrain grid of FLOOR with WALL at the given positions."""
    wall_set = set(walls)
    return [
        WALL if Position(x, y) in wall_set else FLOOR
        for y in range(height)
        for x in range(width)
    ]


class SolidOccupancyError(Exception):
    """Raised when two enabled solids would share a committed tile (§7.3).

    This means a mechanic overrode occupancy without disabling the blocker, or
    otherwise produced an illegal state. Failing immediately keeps the bug local
    to the mutation that caused it rather than corrupting later waves.
    """


@dataclass
class WorldState:
    width: int
    height: int
    terrain: list[TerrainCell]  # row-major: index y * width + x
    entities: dict[EntityId, Entity]
    player_id: EntityId
    globals: dict[str, JsonValue] = field(default_factory=dict)
    turn: int = 0

    # Derived indices, kept consistent by rebuild_indices().
    solid_at: dict[Position, EntityId] = field(default_factory=dict)
    entities_at: dict[Position, list[EntityId]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        assert len(self.terrain) == self.width * self.height, "terrain size mismatch"
        self.rebuild_indices()

    def in_bounds(self, pos: Position) -> bool:
        return 0 <= pos.x < self.width and 0 <= pos.y < self.height

    def terrain_at(self, pos: Position) -> TerrainCell:
        # Callers must stay in bounds; an out-of-range lookup is a bug.
        return self.terrain[pos.y * self.width + pos.x]

    def rebuild_indices(self) -> None:
        """Recompute solid_at/entities_at from entity state and enforce §7.3."""
        solid_at: dict[Position, EntityId] = {}
        entities_at: dict[Position, list[EntityId]] = {}

        # Iterate in id order so index construction is deterministic and any
        # occupancy conflict reports a stable pair.
        for eid in sorted(self.entities):
            entity = self.entities[eid]
            pos = entity.position
            if pos is None:
                continue

            entities_at.setdefault(pos, []).append(eid)

            solid = entity.maybe(Solid)
            if solid is not None and solid.enabled:
                existing = solid_at.get(pos)
                if existing is not None:
                    raise SolidOccupancyError(
                        f"tile {pos} holds two enabled solids: {existing} and {eid}"
                    )
                solid_at[pos] = eid

        self.solid_at = solid_at
        self.entities_at = entities_at

    def player(self) -> Entity:
        return self.entities[self.player_id]


class WorldView:
    """Read-only wrapper over a ``WorldState`` for a single wave.

    Passed to ``expand`` and the resolver, which must only observe state. It is a
    thin proxy (no copy): safe because all expansion and resolution complete
    before any commit mutates the underlying state.
    """

    def __init__(self, state: WorldState) -> None:
        self._state = state

    @property
    def width(self) -> int:
        return self._state.width

    @property
    def height(self) -> int:
        return self._state.height

    @property
    def turn(self) -> int:
        return self._state.turn

    @property
    def player_id(self) -> EntityId:
        return self._state.player_id

    def player(self) -> Entity:
        return self._state.player()

    def in_bounds(self, pos: Position) -> bool:
        return self._state.in_bounds(pos)

    def terrain_at(self, pos: Position) -> TerrainCell:
        return self._state.terrain_at(pos)

    def entity(self, entity_id: EntityId) -> Entity:
        return self._state.entities[entity_id]

    def maybe_entity(self, entity_id: EntityId) -> Entity | None:
        return self._state.entities.get(entity_id)

    def entities(self) -> list[Entity]:
        # id-ordered for deterministic iteration by mechanics.
        return [self._state.entities[eid] for eid in sorted(self._state.entities)]

    def entities_at(self, pos: Position) -> list[EntityId]:
        return list(self._state.entities_at.get(pos, ()))

    def solid_at(self, pos: Position) -> EntityId | None:
        return self._state.solid_at.get(pos)

    def global_value(self, key: str) -> JsonValue:
        return self._state.globals.get(key)
