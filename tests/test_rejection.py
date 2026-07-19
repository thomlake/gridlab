"""Rejections: expected results with no side effects (design 54)."""

from conftest import add, new_state, reaction_engine

from gridlab import (
    Move,
    Position,
    Rejection,
    default_registry,
    encode_state,
    resolve,
    run_activation,
)
from gridlab import Solid
from gridlab import default_type_registry

REG = default_registry()
TYPES = default_type_registry()


def test_rejection_has_reason():
    state = new_state()
    player = add(state, "p", Position(1, 1), Solid())
    add(state, "wall", Position(2, 1), Solid())

    result = resolve(state, Move(player, Position(2, 1)), REG)

    assert isinstance(result, Rejection)
    assert result.code == "blocked"


def test_resolution_does_not_mutate_state():
    state = new_state()
    player = add(state, "p", Position(1, 1), Solid())
    add(state, "wall", Position(2, 1), Solid())
    before = encode_state(TYPES, state)

    resolve(state, Move(player, Position(2, 1)), REG)

    assert encode_state(TYPES, state) == before


def test_rejected_activation_commits_nothing():
    state = new_state()
    player = add(state, "p", Position(1, 1), Solid())
    add(state, "wall", Position(2, 1), Solid())
    before = encode_state(TYPES, state)

    result = run_activation(reaction_engine(), state, Move(player, Position(2, 1)))

    assert result.transactions == []
    assert len(result.rejections) == 1
    assert result.rejections[0].reason.code == "blocked"
    assert encode_state(TYPES, state) == before
