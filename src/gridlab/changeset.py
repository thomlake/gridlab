"""Committed state changes: mutation helpers that also record what changed.

A ``ChangeSet`` is bound to the ``WorldState`` for one mutation batch (a wave's
commit + reactions, or end-of-turn effects). Its helpers mutate the world *and*
append a record, so every state change is observable for reactions, goals,
observation, and replay. It is not an event bus — nothing subscribes; consumers
read the recorded lists after the batch.

Recorded values may be non-JSON (e.g. a ``Direction`` enum); serialization for
agent-visible observations is the observer's job, not the change set's.
"""

from dataclasses import dataclass, field

from gridlab.entity import Entity, Solid
from gridlab.types import EntityId, Position
from gridlab.world import WorldState


@dataclass(frozen=True)
class CommittedMovement:
    entity_id: EntityId
    source: Position
    destination: Position


@dataclass(frozen=True)
class ComponentChange:
    entity_id: EntityId
    component: str  # component class name
    field: str
    old_value: object
    new_value: object


@dataclass(frozen=True)
class TraceRecord:
    label: str
    data: dict[str, object] = field(default_factory=dict)


class ChangeSet:
    """Records committed changes and, when bound to a world, applies them.

    The per-batch change set is created bound to the live ``WorldState``. The
    step-level accumulator is created unbound (``world=None``) and only collects
    records via ``extend``.
    """

    def __init__(self, world: WorldState | None = None) -> None:
        self._world = world
        self.movements: list[CommittedMovement] = []
        self.component_changes: list[ComponentChange] = []
        self.spawned: list[EntityId] = []
        self.removed: list[EntityId] = []
        self.trace: list[TraceRecord] = []

    def _require_world(self) -> WorldState:
        assert self._world is not None, "mutation on an unbound ChangeSet"
        return self._world

    def move(self, entity: Entity, destination: Position) -> None:
        """Move ``entity`` to ``destination`` and record the committed movement.

        Indices are not touched here; the engine rebuilds them once per batch.
        """
        self._require_world()
        source = entity.position
        assert source is not None, "cannot move an entity with no position"
        entity.position = destination
        self.movements.append(CommittedMovement(entity.id, source, destination))

    def set_component_field(
        self, entity: Entity, component: type, field: str, value: object
    ) -> None:
        """Set ``entity``'s component field, recording old and new values."""
        self._require_world()
        instance = entity.get(component)
        old = getattr(instance, field)
        setattr(instance, field, value)
        self.component_changes.append(
            ComponentChange(entity.id, component.__name__, field, old, value)
        )

    def disable_solid(self, entity: Entity) -> None:
        """Common override companion: stop an entity contending for its tile."""
        self.set_component_field(entity, Solid, "enabled", False)

    def spawn(self, entity: Entity) -> None:
        world = self._require_world()
        assert entity.id not in world.entities, f"duplicate spawn of {entity.id}"
        world.entities[entity.id] = entity
        self.spawned.append(entity.id)

    def remove(self, entity_id: EntityId) -> None:
        world = self._require_world()
        del world.entities[entity_id]
        self.removed.append(entity_id)

    def record(self, label: str, **data: object) -> None:
        self.trace.append(TraceRecord(label, dict(data)))

    def extend(self, other: "ChangeSet") -> None:
        """Absorb another change set's records (for step-level accumulation)."""
        self.movements.extend(other.movements)
        self.component_changes.extend(other.component_changes)
        self.spawned.extend(other.spawned)
        self.removed.extend(other.removed)
        self.trace.extend(other.trace)
