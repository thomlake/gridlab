"""Resolution: request -> transaction expansion and rejections (design 54)."""

from conftest import add, new_state

from gridlab import (
    Attack,
    Move,
    Open,
    Position,
    Rejection,
    Relocate,
    RemoveComponent,
    SetComponent,
    Swap,
    Teleport,
    Transaction,
    Wait,
    default_registry,
    resolve,
)
from gridlab import Damage
from gridlab import (
    CanPush,
    Door,
    Health,
    Inventory,
    Key,
    Pushable,
    Solid,
)

REG = default_registry()


def test_move_into_empty_tile():
    state = new_state()
    player = add(state, "p", Position(1, 1), Solid())

    result = resolve(state, Move(player, Position(2, 1)), REG)

    assert isinstance(result, Transaction)
    assert result.changes == (
        Relocate(player, Position(1, 1), Position(2, 1)),
    )


def test_move_into_wall_is_blocked():
    state = new_state()
    player = add(state, "p", Position(1, 1), Solid())
    add(state, "wall", Position(2, 1), Solid())

    result = resolve(state, Move(player, Position(2, 1)), REG)

    assert isinstance(result, Rejection)
    assert result.code == "blocked"


def test_non_adjacent_move_rejected():
    state = new_state()
    player = add(state, "p", Position(1, 1), Solid())

    result = resolve(state, Move(player, Position(3, 1)), REG)

    assert isinstance(result, Rejection)
    assert result.code == "non_adjacent_move"


def test_single_push():
    state = new_state()
    player = add(state, "p", Position(1, 1), Solid(), CanPush())
    crate = add(state, "c", Position(2, 1), Solid(), Pushable())

    result = resolve(state, Move(player, Position(2, 1)), REG)

    assert isinstance(result, Transaction)
    # Innermost push first, then the mover.
    assert result.changes == (
        Relocate(crate, Position(2, 1), Position(3, 1)),
        Relocate(player, Position(1, 1), Position(2, 1)),
    )


def test_blocked_push():
    state = new_state()
    player = add(state, "p", Position(1, 1), Solid(), CanPush())
    add(state, "c", Position(2, 1), Solid(), Pushable())
    add(state, "wall", Position(3, 1), Solid())

    result = resolve(state, Move(player, Position(2, 1)), REG)

    assert isinstance(result, Rejection)
    assert result.code == "blocked"


def test_push_requires_can_push():
    state = new_state()
    player = add(state, "p", Position(1, 1), Solid())  # no CanPush
    add(state, "c", Position(2, 1), Solid(), Pushable())

    result = resolve(state, Move(player, Position(2, 1)), REG)

    assert isinstance(result, Rejection)
    assert result.code == "blocked"


def test_multi_crate_push():
    state = new_state()
    player = add(state, "p", Position(1, 1), Solid(), CanPush())
    # Chain-pushing crates carry both CanPush and Pushable: crate1 transmits the
    # shove to crate2.
    crate1 = add(state, "c1", Position(2, 1), Solid(), Pushable(), CanPush())
    crate2 = add(state, "c2", Position(3, 1), Solid(), Pushable(), CanPush())

    result = resolve(state, Move(player, Position(2, 1)), REG)

    assert isinstance(result, Transaction)
    assert result.changes == (
        Relocate(crate2, Position(3, 1), Position(4, 1)),
        Relocate(crate1, Position(2, 1), Position(3, 1)),
        Relocate(player, Position(1, 1), Position(2, 1)),
    )


def test_anchor_crate_stops_chain():
    # A Pushable-only crate (no CanPush) cannot transmit a shove: pushing it
    # into another crate is blocked.
    state = new_state()
    player = add(state, "p", Position(1, 1), Solid(), CanPush())
    add(state, "anchor", Position(2, 1), Solid(), Pushable())  # no CanPush
    add(state, "c2", Position(3, 1), Solid(), Pushable(), CanPush())

    result = resolve(state, Move(player, Position(2, 1)), REG)

    assert isinstance(result, Rejection)
    assert result.code == "blocked"


def test_teleport():
    state = new_state()
    player = add(state, "p", Position(1, 1), Solid())

    result = resolve(state, Teleport(player, Position(9, 9)), REG)

    assert isinstance(result, Transaction)
    assert result.changes == (
        Relocate(player, Position(1, 1), Position(9, 9)),
    )


def test_teleport_onto_solid_rejected():
    state = new_state()
    player = add(state, "p", Position(1, 1), Solid())
    add(state, "wall", Position(9, 9), Solid())

    result = resolve(state, Teleport(player, Position(9, 9)), REG)

    assert isinstance(result, Rejection)
    assert result.code == "invalid_teleport_destination"


def test_swap():
    state = new_state()
    a = add(state, "a", Position(1, 1), Solid())
    b = add(state, "b", Position(5, 5), Solid())

    result = resolve(state, Swap(a, b), REG)

    assert isinstance(result, Transaction)
    assert result.changes == (
        Relocate(a, Position(1, 1), Position(5, 5)),
        Relocate(b, Position(5, 5), Position(1, 1)),
    )


def test_wait_is_empty_transaction():
    state = new_state()
    player = add(state, "p", Position(1, 1))

    result = resolve(state, Wait(player), REG)

    assert isinstance(result, Transaction)
    assert result.changes == ()


def test_locked_door_blocks_without_key():
    state = new_state()
    player = add(state, "p", Position(1, 1), Solid(), CanPush())
    add(state, "door", Position(2, 1), Solid(), Door(key_id="gold"))

    result = resolve(state, Move(player, Position(2, 1)), REG)

    assert isinstance(result, Rejection)
    assert result.code == "blocked"


def test_move_through_door_with_key_opens_it():
    state = new_state()
    key = add(state, "key", Key("gold"))
    player = add(
        state, "p", Position(1, 1), Solid(), CanPush(), Inventory(items=(key,))
    )
    door = add(state, "door", Position(2, 1), Solid(), Door(key_id="gold"))

    result = resolve(state, Move(player, Position(2, 1)), REG)

    assert isinstance(result, Transaction)
    assert SetComponent(door, Door(key_id="gold", open=True)) in result.changes
    assert RemoveComponent(door, Solid) in result.changes
    assert Relocate(player, Position(1, 1), Position(2, 1)) in result.changes


def test_open_directly():
    state = new_state()
    key = add(state, "key", Key("gold"))
    player = add(state, "p", Position(1, 1), Inventory(items=(key,)))
    door = add(state, "door", Position(2, 1), Solid(), Door(key_id="gold"))

    result = resolve(state, Open(player, door), REG)

    assert isinstance(result, Transaction)
    assert SetComponent(door, Door(key_id="gold", open=True)) in result.changes


def test_open_without_key_rejected():
    state = new_state()
    player = add(state, "p", Position(1, 1), Inventory())
    door = add(state, "door", Position(2, 1), Solid(), Door(key_id="gold"))

    result = resolve(state, Open(player, door), REG)

    assert isinstance(result, Rejection)
    assert result.code == "missing_key"


def test_attack_emits_damage():
    state = new_state()
    attacker = add(state, "a", Position(1, 1))
    target = add(state, "t", Position(2, 1), Health(3, 3))

    result = resolve(state, Attack(attacker, target), REG)

    assert isinstance(result, Transaction)
    assert result.changes == (Damage(target, 1),)


def test_attack_out_of_range_rejected():
    state = new_state()
    attacker = add(state, "a", Position(1, 1))
    target = add(state, "t", Position(5, 1), Health(3, 3))

    result = resolve(state, Attack(attacker, target), REG)

    assert isinstance(result, Rejection)
    assert result.code == "out_of_range"
