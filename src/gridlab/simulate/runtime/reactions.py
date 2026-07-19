"""Reactions: immediate consequences of a committed transaction.

Reactions observe post-commit state, the committed transaction, and the state
delta, then return more requests. Two styles compose here (design Part VII):

  * delta-driven state maintenance (pressure plates, hazards) recompute desired
    state from affected regions, so they work regardless of *why* a tile
    changed -- move, push, teleport, swap, create, or destroy;
  * transaction-driven semantic reactions (immediate mirror) respond to a
    specific canonical change (`Relocate`).

Reaction order is deterministic: registration order (design Section 32).
"""

from typing import Callable, Iterable, Iterator

from gridlab.simulate.ops.change import Damage, DestroyEntity, Relocate, SetComponent
from gridlab.simulate.model.components import Hazard, Health, Mirror, PressurePlate
from gridlab.simulate.ops.delta import StateDelta
from gridlab.simulate.model.geometry import reflect
from gridlab.simulate.model.ids import EntityId
from gridlab.simulate.ops.request import Move, Request
from gridlab.simulate.model.state import StateView, is_enabled_solid
from gridlab.simulate.ops.transaction import Transaction

ReactionFn = Callable[[StateView, Transaction, StateDelta], Iterable[Request]]


class ReactionRegistry:
    """An ordered list of reaction rules; dispatched in registration order."""

    def __init__(self) -> None:
        self._reactions: list[ReactionFn] = []

    def register(self, reaction: ReactionFn) -> None:
        self._reactions.append(reaction)

    def react(
        self, state: StateView, transaction: Transaction, delta: StateDelta
    ) -> list[Request]:
        requests: list[Request] = []

        for reaction in self._reactions:
            requests.extend(reaction(state, transaction, delta))

        return requests


# --- Delta-driven maintenance -------------------------------------------------


def react_pressure_plates(
    state: StateView, transaction: Transaction, delta: StateDelta
) -> Iterator[Request]:
    """Recompute each affected plate's active flag from current occupancy."""

    for position in delta.changed_positions:
        for plate in _components_at(state, position, PressurePlate):
            active = any(
                is_enabled_solid(state, occupant)
                for occupant in state.entities_at(position)
                if occupant != plate
            )
            current = state.get_component(plate, PressurePlate)

            if current is not None and current.active != active:
                yield SetComponent(
                    entity=plate, component=PressurePlate(active=active)
                )


def react_hazard_damage(
    state: StateView, transaction: Transaction, delta: StateDelta
) -> Iterator[Request]:
    """Damage entities with Health that entered a hazard's tile."""

    for position in delta.changed_positions:
        occupants = state.entities_at(position)
        hazards = [e for e in occupants if state.has_component(e, Hazard)]

        if not hazards:
            continue

        total = sum(
            state.get_component(e, Hazard).damage  # type: ignore[union-attr]
            for e in hazards
        )

        for occupant in occupants:
            if occupant in hazards:
                continue

            if state.has_component(occupant, Health):
                yield Damage(entity=occupant, amount=total)


def react_death(
    state: StateView, transaction: Transaction, delta: StateDelta
) -> Iterator[Request]:
    """Destroy any entity whose Health has dropped to zero."""

    for entity_id in delta.changed_entities:
        health = state.get_component(entity_id, Health)

        if health is not None and health.current <= 0:
            yield DestroyEntity(entity=entity_id)


# --- Transaction-driven semantics ---------------------------------------------


def react_immediate_mirror(
    state: StateView, transaction: Transaction, delta: StateDelta
) -> Iterator[Request]:
    """Move mirror entities opposite to any relocation they track."""

    for change in transaction.changes:
        if not isinstance(change, Relocate):
            continue

        displacement = change.destination - change.source

        for mirror in _mirrors_of(state, change.entity):
            source = state.position_of(mirror)

            if source is None:
                continue

            yield Move(entity=mirror, destination=source + reflect(displacement))


# --- Helpers ------------------------------------------------------------------


def _components_at(
    state: StateView, position: "object", component_type: type
) -> list[EntityId]:
    return [
        entity
        for entity in state.entities_at(position)  # type: ignore[arg-type]
        if state.has_component(entity, component_type)
    ]


def _mirrors_of(state: StateView, target: EntityId) -> list[EntityId]:
    from gridlab.simulate.runtime.outcome import state_all_ids

    result = []

    for entity_id in state_all_ids(state):
        mirror = state.get_component(entity_id, Mirror)

        if mirror is not None and mirror.target == target:
            result.append(entity_id)

    return result


# --- Registry assembly --------------------------------------------------------


def register_default_reactions(registry: ReactionRegistry) -> None:
    """Register V1 reactions in deterministic order."""

    registry.register(react_pressure_plates)
    registry.register(react_hazard_damage)
    registry.register(react_death)
    registry.register(react_immediate_mirror)


def default_reaction_registry() -> ReactionRegistry:
    registry = ReactionRegistry()
    register_default_reactions(registry)

    return registry
