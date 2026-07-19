"""Transaction validation: enforcing engine invariants.

Resolution implements game rules; validation enforces engine invariants over
the *complete* transaction (design Section 28). A validation failure means a
resolver produced an impossible transaction -- a programming error -- so it
raises rather than returning a rejection.

Validation runs the transaction on a throwaway copy so it can check per-change
preconditions against evolving state and the one-solid invariant on the result.
"""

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
from gridlab.simulate.model.geometry import Position
from gridlab.simulate.model.state import State, is_enabled_solid
from gridlab.simulate.ops.apply import apply_change
from gridlab.simulate.ops.transaction import Transaction


class ValidationError(Exception):
    """Raised when a transaction violates an engine invariant."""

    pass


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValidationError(message)


def _validate_change(state: State, change: Change) -> None:
    """Check a change's preconditions against the current (evolving) copy."""

    if isinstance(change, Relocate):
        _require(state.exists(change.entity), f"relocate missing entity {change.entity.value}")
        current = state.position_of(change.entity)
        _require(
            current == change.source,
            f"relocate source mismatch for {change.entity.value}: "
            f"{current} != {change.source}",
        )

    elif isinstance(change, SetComponent):
        _require(state.exists(change.entity), f"set on missing entity {change.entity.value}")

    elif isinstance(change, AddComponent):
        _require(state.exists(change.entity), f"add on missing entity {change.entity.value}")
        _require(
            not state.has_component(change.entity, type(change.component)),
            f"add duplicate component {type(change.component).__name__}",
        )

    elif isinstance(change, RemoveComponent):
        _require(state.exists(change.entity), f"remove on missing entity {change.entity.value}")

    elif isinstance(change, CreateEntity):
        _require(
            not state.exists(change.entity.id),
            f"create duplicate entity {change.entity.id.value}",
        )

    elif isinstance(change, DestroyEntity):
        _require(state.exists(change.entity), f"destroy missing entity {change.entity.value}")

    elif isinstance(change, Damage):
        _require(state.exists(change.entity), f"damage missing entity {change.entity.value}")

    else:
        raise TypeError(f"unknown change type: {type(change).__name__}")


def _validate_occupancy(state: State) -> None:
    """Enforce: at most one enabled solid per tile after the transaction."""

    solids_by_position: dict[Position, list[str]] = {}

    for entity_id, entity in state.entities.items():
        position = entity.get(Position)

        if position is None:
            continue

        if is_enabled_solid(state, entity_id):
            solids_by_position.setdefault(position, []).append(entity_id.value)

    for position, occupants in solids_by_position.items():
        _require(
            len(occupants) <= 1,
            f"multiple enabled solids at {position}: {occupants}",
        )


def validate_or_raise(state: State, transaction: Transaction) -> None:
    """Validate the whole transaction; raise `ValidationError` on any violation."""

    projected = state.copy()

    for change in transaction.changes:
        _validate_change(projected, change)
        apply_change(projected, change)

    _validate_occupancy(projected)
