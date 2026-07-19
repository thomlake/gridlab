"""State deltas: a normalized summary of what a transaction affected.

A delta describes *affected* state, not merely the explicit changes: relocating
an entity affects both its old and new tiles; destroying a positioned entity
affects its former tile. Reactions dispatch off these regions so they can
recompute from current truth rather than enumerate causes (design Part VI/VII).
"""

from dataclasses import dataclass

from gridlab.simulate.ops.change import (
    AddComponent,
    Change,
    CreateEntity,
    Damage,
    DestroyEntity,
    Relocate,
    RemoveComponent,
    SetComponent,
)
from gridlab.simulate.model.components import Health
from gridlab.simulate.model.component import Component
from gridlab.simulate.model.geometry import Position
from gridlab.simulate.model.ids import EntityId
from gridlab.simulate.model.state import State
from gridlab.simulate.ops.transaction import Transaction


@dataclass(frozen=True)
class StateDelta:
    """Which parts of the world a committed transaction affected."""

    changed_entities: frozenset[EntityId]
    changed_positions: frozenset[Position]
    changed_components: frozenset[tuple[EntityId, type[Component]]]
    created_entities: frozenset[EntityId]
    destroyed_entities: frozenset[EntityId]


def compute_delta(before: State, transaction: Transaction) -> StateDelta:
    """Compute the delta for a transaction against pre-commit state.

    Must be called before the transaction is applied, so old positions of
    removed/destroyed components can still be read.
    """

    entities: set[EntityId] = set()
    positions: set[Position] = set()
    components: set[tuple[EntityId, type[Component]]] = set()
    created: set[EntityId] = set()
    destroyed: set[EntityId] = set()

    for change in transaction.changes:
        if isinstance(change, Relocate):
            entities.add(change.entity)
            positions.add(change.source)
            positions.add(change.destination)
            components.add((change.entity, Position))

        elif isinstance(change, SetComponent):
            entities.add(change.entity)
            components.add((change.entity, type(change.component)))

            if isinstance(change.component, Position):
                positions.add(change.component)
                old = before.position_of(change.entity)

                if old is not None:
                    positions.add(old)

        elif isinstance(change, AddComponent):
            entities.add(change.entity)
            components.add((change.entity, type(change.component)))

            if isinstance(change.component, Position):
                positions.add(change.component)

        elif isinstance(change, RemoveComponent):
            entities.add(change.entity)
            components.add((change.entity, change.component_type))

            if change.component_type is Position:
                old = before.position_of(change.entity)

                if old is not None:
                    positions.add(old)

        elif isinstance(change, CreateEntity):
            created.add(change.entity.id)
            entities.add(change.entity.id)

            for component_type, component in change.entity.components.items():
                components.add((change.entity.id, component_type))

                if isinstance(component, Position):
                    positions.add(component)

        elif isinstance(change, DestroyEntity):
            destroyed.add(change.entity)
            entities.add(change.entity)
            old = before.position_of(change.entity)

            if old is not None:
                positions.add(old)

            existing = before.entities.get(change.entity)

            if existing is not None:
                for component_type in existing.components:
                    components.add((change.entity, component_type))

        elif isinstance(change, Damage):
            entities.add(change.entity)
            components.add((change.entity, Health))

        else:
            raise TypeError(f"unknown change type: {type(change).__name__}")

    return StateDelta(
        changed_entities=frozenset(entities),
        changed_positions=frozenset(positions),
        changed_components=frozenset(components),
        created_entities=frozenset(created),
        destroyed_entities=frozenset(destroyed),
    )
