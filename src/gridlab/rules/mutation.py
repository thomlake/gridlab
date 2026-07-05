"""The transaction-like mutation context (design §12.6).

Effects submit *proposed* mutations rather than touching shared state directly.
Buffered ops are applied together on ``flush``, which emits the corresponding
events through the shared bus and validates structural invariants, so a failing
effect cannot leave the world half-modified.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..core.entities import Entity, EntityId, SpatialIndex
from ..core.errors import InvariantViolation
from ..core.events import EventBus, EventType, Stage
from ..core.geometry import Position
from ..core.resolution import MoveIntent
from ..core.rng import RngHub
from ..core.state import WorldState


@dataclass
class _SetComponentField:
    entity_id: EntityId
    kind: str
    field_name: str
    value: Any


@dataclass
class _MoveEntity:
    entity_id: EntityId
    destination: Position


@dataclass
class _SpawnEntity:
    entity: Entity


@dataclass
class _RemoveEntity:
    entity_id: EntityId


@dataclass
class _SetGlobal:
    key: str
    value: Any


@dataclass
class _EmitEvent:
    type: EventType
    source_id: EntityId | None
    target_id: EntityId | None
    position: Position | None
    public: bool
    data: dict[str, Any]


class Mutator:
    """Turn-scoped accumulator of world mutations, rewards, and intents."""

    def __init__(self, world: WorldState, bus: EventBus, rng: RngHub) -> None:
        self.world = world
        self.bus = bus
        self.rng = rng
        self.stage: Stage = Stage.RESOLVE_PLAYER_ACTION
        self.reward: float = 0.0
        self.terminated: bool = False
        self.success: bool | None = None
        self.intents: list[MoveIntent] = []
        self._ops: list[Any] = []

    # -- buffered structural mutations --

    def set_component_field(self, entity_id: EntityId, kind: str, field_name: str, value: Any) -> None:
        self._ops.append(_SetComponentField(entity_id, kind, field_name, value))

    def move_entity(self, entity_id: EntityId, destination: Position) -> None:
        self._ops.append(_MoveEntity(entity_id, destination))

    def spawn_entity(self, entity: Entity) -> None:
        self._ops.append(_SpawnEntity(entity))

    def remove_entity(self, entity_id: EntityId) -> None:
        self._ops.append(_RemoveEntity(entity_id))

    def set_global(self, key: str, value: Any) -> None:
        self._ops.append(_SetGlobal(key, value))

    def emit_event(
        self,
        type: EventType,
        *,
        source_id: EntityId | None = None,
        target_id: EntityId | None = None,
        position: Position | None = None,
        public: bool = True,
        data: dict[str, Any] | None = None,
    ) -> None:
        self._ops.append(
            _EmitEvent(type, source_id, target_id, position, public, data or {})
        )

    # -- immediate (non-structural) accumulation --

    def add_reward(self, amount: float) -> None:
        self.reward += amount

    def end_episode(self, success: bool) -> None:
        self.terminated = True
        self.success = success

    def propose_move(self, intent: MoveIntent) -> None:
        self.intents.append(intent)

    # -- commit --

    def flush(self) -> int:
        """Apply buffered ops in submission order. Returns count of events emitted."""
        before = len(self.bus.events)
        for op in self._ops:
            self._apply(op)
        self._ops.clear()
        # Validate the committed-state occupancy invariant (design §8.1).
        SpatialIndex.build(self.world.entities.values(), validate=True)
        return len(self.bus.events) - before

    def _apply(self, op: Any) -> None:
        world = self.world
        if isinstance(op, _SetComponentField):
            entity = world.entities.get(op.entity_id)
            if entity is None:
                raise InvariantViolation(f"set_component_field on missing entity {op.entity_id}")
            component = entity.components.get(op.kind)
            if component is None:
                raise InvariantViolation(
                    f"entity {op.entity_id} has no component {op.kind!r}"
                )
            old = getattr(component, op.field_name)
            updated = component.model_copy(update={op.field_name: op.value})
            new_components = dict(entity.components)
            new_components[op.kind] = updated
            world.entities[op.entity_id] = entity.model_copy(update={"components": new_components})
            self.bus.emit(
                self.stage,
                EventType.COMPONENT_CHANGED,
                target_id=op.entity_id,
                position=entity.position,
                data={"component": op.kind, "field": op.field_name, "old": old, "new": op.value},
            )
        elif isinstance(op, _MoveEntity):
            entity = world.entities.get(op.entity_id)
            if entity is None:
                raise InvariantViolation(f"move on missing entity {op.entity_id}")
            source = entity.position
            world.entities[op.entity_id] = entity.model_copy(update={"position": op.destination})
            if source is not None:
                self.bus.emit(self.stage, EventType.ENTITY_LEFT_CELL, source_id=op.entity_id, position=source)
            self.bus.emit(
                self.stage,
                EventType.ENTITY_MOVED,
                source_id=op.entity_id,
                position=op.destination,
                data={"from": source.model_dump() if source else None},
            )
            self.bus.emit(self.stage, EventType.ENTITY_ENTERED_CELL, source_id=op.entity_id, position=op.destination)
        elif isinstance(op, _SpawnEntity):
            world.entities[op.entity.id] = op.entity
            self.bus.emit(self.stage, EventType.ENTITY_SPAWNED, target_id=op.entity.id, position=op.entity.position)
        elif isinstance(op, _RemoveEntity):
            entity = world.entities.pop(op.entity_id, None)
            if entity is not None:
                self.bus.emit(self.stage, EventType.ENTITY_REMOVED, target_id=op.entity_id, position=entity.position)
        elif isinstance(op, _SetGlobal):
            old = world.globals.get(op.key)
            world.globals.set(op.key, op.value)
            self.bus.emit(self.stage, EventType.GLOBAL_CHANGED, data={"key": op.key, "old": old, "new": op.value})
        elif isinstance(op, _EmitEvent):
            self.bus.emit(
                self.stage,
                op.type,
                source_id=op.source_id,
                target_id=op.target_id,
                position=op.position,
                public=op.public,
                data=op.data,
            )
        else:  # pragma: no cover - defensive
            raise InvariantViolation(f"unknown mutation op {op!r}")
