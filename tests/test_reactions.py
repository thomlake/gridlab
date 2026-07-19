"""Reactions: composition across causes (design 54).

A pressure plate must reach the correct state no matter *how* occupancy changed,
using one delta-driven rule; the immediate mirror reacts to the canonical
`Relocate` regardless of the intent that produced it.
"""

from conftest import add, new_state, reaction_engine

from gridlab import (
    CreateEntity,
    DestroyEntity,
    Entity,
    EntityId,
    Move,
    Position,
    Swap,
    Teleport,
    run_activation,
)
from gridlab import Key, Mirror, PressurePlate, Solid

ENGINE = reaction_engine()


def _plate_active(state, plate) -> bool:
    return state.get_component(plate, PressurePlate).active


def test_plate_activates_on_walk():
    state = new_state()
    player = add(state, "p", Position(1, 1), Solid())
    plate = add(state, "plate", Position(2, 1), PressurePlate(False))

    run_activation(ENGINE, state, Move(player, Position(2, 1)))

    assert _plate_active(state, plate)


def test_plate_activates_on_push():
    state = new_state()
    from gridlab import CanPush, Pushable

    player = add(state, "p", Position(1, 1), Solid(), CanPush())
    add(state, "c", Position(2, 1), Solid(), Pushable())
    plate = add(state, "plate", Position(3, 1), PressurePlate(False))

    run_activation(ENGINE, state, Move(player, Position(2, 1)))

    assert _plate_active(state, plate)


def test_plate_activates_on_teleport():
    state = new_state()
    player = add(state, "p", Position(1, 1), Solid())
    plate = add(state, "plate", Position(8, 8), PressurePlate(False))

    run_activation(ENGINE, state, Teleport(player, Position(8, 8)))

    assert _plate_active(state, plate)


def test_plate_deactivates_on_swap_away():
    state = new_state()
    # Solid occupant sits on the plate (active); swap it away for a non-solid.
    occupant = add(state, "occ", Position(2, 1), Solid())
    key = add(state, "key", Position(5, 5), Key("gold"))
    plate = add(state, "plate", Position(2, 1), PressurePlate(True))

    run_activation(ENGINE, state, Swap(occupant, key))

    assert not _plate_active(state, plate)


def test_plate_activates_on_create():
    state = new_state()
    plate = add(state, "plate", Position(4, 4), PressurePlate(False))
    created = Entity.create(EntityId("block"), Position(4, 4), Solid())

    run_activation(ENGINE, state, CreateEntity(created))

    assert _plate_active(state, plate)


def test_plate_deactivates_on_destroy():
    state = new_state()
    block = add(state, "block", Position(4, 4), Solid())
    plate = add(state, "plate", Position(4, 4), PressurePlate(True))

    run_activation(ENGINE, state, DestroyEntity(block))

    assert not _plate_active(state, plate)


def test_immediate_mirror_reflects_move():
    state = new_state()
    player = add(state, "p", Position(1, 1), Solid())
    mirror = add(state, "m", Position(5, 5), Solid(), Mirror(target=player))

    run_activation(ENGINE, state, Move(player, Position(2, 1)))

    # Player displacement (+1, 0) reflects to (-1, 0): mirror moves west.
    assert state.position_of(mirror) == Position(4, 5)


def test_immediate_mirror_reflects_teleport():
    state = new_state()
    player = add(state, "p", Position(1, 1), Solid())
    mirror = add(state, "m", Position(5, 5), Solid(), Mirror(target=player))

    # A one-step teleport produces the same Relocate a move would; the mirror
    # composes across the intent type.
    run_activation(ENGINE, state, Teleport(player, Position(0, 1)))

    # Displacement (-1, 0) reflects to (+1, 0): mirror moves east.
    assert state.position_of(mirror) == Position(6, 5)
