"""State delta: affected regions, not just explicit changes (design 54)."""

from conftest import add, new_state

from gridlab import (
    CreateEntity,
    DestroyEntity,
    Entity,
    EntityId,
    Rejection,
    Move,
    Position,
    Transaction,
    commit,
    compute_delta,
    default_registry,
    resolve,
)
from gridlab import Solid

REG = default_registry()


def test_relocate_affects_both_tiles():
    state = new_state()
    player = add(state, "p", Position(1, 1), Solid())
    transaction = resolve(state, Move(player, Position(2, 1)), REG)
    assert not isinstance(transaction, Rejection)

    delta = commit(state, transaction)

    assert delta.changed_positions == frozenset({Position(1, 1), Position(2, 1)})
    assert player in delta.changed_entities
    assert (player, Position) in delta.changed_components


def test_create_affects_new_tile():
    state = new_state()
    created = EntityId("n")
    transaction = Transaction(
        (CreateEntity(Entity.create(created, Position(2, 2), Solid())),)
    )

    delta = compute_delta(state, transaction)

    assert created in delta.created_entities
    assert Position(2, 2) in delta.changed_positions


def test_destroy_affects_former_tile():
    state = new_state()
    victim = add(state, "v", Position(3, 3), Solid())
    transaction = Transaction((DestroyEntity(victim),))

    delta = compute_delta(state, transaction)

    assert victim in delta.destroyed_entities
    assert Position(3, 3) in delta.changed_positions
