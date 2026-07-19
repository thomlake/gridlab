"""Authoritative state and spatial index.

`State` is the one authoritative world. It exposes read-only queries (the
`StateView` protocol) and low-level mutators. Applying `Change`s to a state, and
the projected-state seam used during resolution, live in `ops` (`ops.apply`,
`ops.projected`) so this model layer depends on nothing above it.
"""

from dataclasses import dataclass, field
from typing import Protocol, TypeVar, runtime_checkable

from gridlab.simulate.model.component import Component
from gridlab.simulate.model.components import Disabled, Pushable, Solid
from gridlab.simulate.model.entity import Entity
from gridlab.simulate.model.geometry import Position
from gridlab.simulate.model.ids import EntityId, allocate_entity_id

C = TypeVar("C", bound=Component)

_MASK64 = (1 << 64) - 1


# --- Determinism --------------------------------------------------------------


@dataclass
class RngState:
    """A deterministic, serializable RNG (splitmix64).

    Simulation-owned randomness keeps replays reproducible; mechanics must draw
    from this rather than the global `random` module or wall-clock time.
    """

    state: int = 0

    def _next(self) -> int:
        self.state = (self.state + 0x9E3779B97F4A7C15) & _MASK64
        z = self.state
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & _MASK64
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & _MASK64
        return (z ^ (z >> 31)) & _MASK64

    def randint(self, n: int) -> int:
        """A uniform-ish integer in [0, n)."""

        if n <= 0:
            raise ValueError("n must be positive")

        return self._next() % n

    def copy(self) -> "RngState":
        return RngState(self.state)


# --- Read interface -----------------------------------------------------------


@runtime_checkable
class StateView(Protocol):
    """The read-only query surface shared by committed and projected state."""

    def exists(self, entity: EntityId) -> bool: ...

    def get_component(
        self, entity: EntityId, component_type: type[C]
    ) -> C | None: ...

    def has_component(
        self, entity: EntityId, component_type: type[Component]
    ) -> bool: ...

    def position_of(self, entity: EntityId) -> Position | None: ...

    def entities_at(self, position: Position) -> tuple[EntityId, ...]: ...


# --- Spatial index ------------------------------------------------------------


@dataclass
class SpatialIndex:
    """Derived tile -> occupants map for efficient occupancy queries.

    Indexes every positioned entity (not just solids); mechanics filter by
    component. It intentionally does not enforce the one-solid invariant -- that
    is the validator's job on the final transaction, which lets coupled
    relocations (Swap) pass through transient multi-occupancy.
    """

    _by_position: dict[Position, set[EntityId]] = field(default_factory=dict)

    def at(self, position: Position) -> tuple[EntityId, ...]:
        return tuple(sorted(self._by_position.get(position, ())))

    def add_entity(self, entity: EntityId, position: Position) -> None:
        self._by_position.setdefault(position, set()).add(entity)

    def remove_entity(self, entity: EntityId, position: Position) -> None:
        bucket = self._by_position.get(position)

        if bucket is None:
            return

        bucket.discard(entity)

        if not bucket:
            del self._by_position[position]

    def move_entity(
        self,
        entity: EntityId,
        old: Position | None,
        new: Position | None,
    ) -> None:
        if old is not None:
            self.remove_entity(entity, old)

        if new is not None:
            self.add_entity(entity, new)

    def copy(self) -> "SpatialIndex":
        return SpatialIndex(
            {pos: set(ids) for pos, ids in self._by_position.items()}
        )


def build_spatial_index(entities: dict[EntityId, Entity]) -> SpatialIndex:
    """Rebuild the spatial index from entity components (used after load)."""

    index = SpatialIndex()

    for entity_id, entity in entities.items():
        position = entity.get(Position)

        if position is not None:
            index.add_entity(entity_id, position)

    return index


# --- State --------------------------------------------------------------------


@dataclass
class State:
    """The authoritative world state."""

    entities: dict[EntityId, Entity] = field(default_factory=dict)
    next_entity_id: int = 0
    rng: RngState = field(default_factory=RngState)
    spatial: SpatialIndex = field(default_factory=SpatialIndex)

    # --- StateView (reads) ---

    def exists(self, entity: EntityId) -> bool:
        return entity in self.entities

    def get_component(
        self, entity: EntityId, component_type: type[C]
    ) -> C | None:
        found = self.entities.get(entity)

        if found is None:
            return None

        return found.get(component_type)

    def has_component(
        self, entity: EntityId, component_type: type[Component]
    ) -> bool:
        found = self.entities.get(entity)

        return found is not None and found.has(component_type)

    def position_of(self, entity: EntityId) -> Position | None:
        return self.get_component(entity, Position)

    def entities_at(self, position: Position) -> tuple[EntityId, ...]:
        return self.spatial.at(position)

    # --- Allocation ---

    def allocate_id(self) -> EntityId:
        entity_id, self.next_entity_id = allocate_entity_id(self.next_entity_id)

        return entity_id

    # --- Mutators (driven by ops.apply.apply_change) ---

    def add_entity(self, entity: Entity) -> None:
        if entity.id in self.entities:
            raise ValueError(f"entity already exists: {entity.id.value}")

        self.entities[entity.id] = entity
        position = entity.get(Position)

        if position is not None:
            self.spatial.add_entity(entity.id, position)

    def destroy_entity(self, entity: EntityId) -> None:
        found = self.entities.pop(entity, None)

        if found is None:
            raise ValueError(f"entity missing: {entity.value}")

        position = found.get(Position)

        if position is not None:
            self.spatial.remove_entity(entity, position)

    def set_component(self, entity: EntityId, component: Component) -> None:
        found = self.entities[entity]
        component_type = type(component)
        old = found.get(component_type)
        found.components[component_type] = component

        # A Position write is also an occupancy change.
        if component_type is Position:
            self.spatial.move_entity(entity, old, component)  # type: ignore[arg-type]

    def add_component(self, entity: EntityId, component: Component) -> None:
        found = self.entities[entity]
        component_type = type(component)

        if component_type in found.components:
            raise ValueError(
                f"component already present: {component_type.__name__}"
            )

        self.set_component(entity, component)

    def remove_component(
        self, entity: EntityId, component_type: type[Component]
    ) -> None:
        found = self.entities[entity]
        old = found.components.pop(component_type, None)

        if old is not None and component_type is Position:
            self.spatial.remove_entity(entity, old)  # type: ignore[arg-type]

    def relocate(
        self, entity: EntityId, source: Position, destination: Position
    ) -> None:
        found = self.entities[entity]
        found.components[Position] = destination
        self.spatial.move_entity(entity, source, destination)

    def copy(self) -> "State":
        """A structural copy safe to mutate independently of the original."""

        return State(
            entities={eid: e.copy() for eid, e in self.entities.items()},
            next_entity_id=self.next_entity_id,
            rng=self.rng.copy(),
            spatial=self.spatial.copy(),
        )


# --- Domain query helpers -----------------------------------------------------


def is_enabled_solid(state: StateView, entity: EntityId) -> bool:
    """True if the entity blocks its tile: solid and not disabled."""

    return state.has_component(entity, Solid) and not state.has_component(
        entity, Disabled
    )


def solid_at(state: StateView, position: Position) -> EntityId | None:
    """The enabled solid occupying a tile, or None.

    At most one exists after a valid commit. During resolution (e.g. mid-swap)
    projected state may transiently hold two; this returns the first in
    deterministic id order, and resolvers must not rely on it across coupled
    relocations.
    """

    for entity in state.entities_at(position):
        if is_enabled_solid(state, entity):
            return entity

    return None


def is_pushable(state: StateView, entity: EntityId) -> bool:
    return state.has_component(entity, Pushable)
