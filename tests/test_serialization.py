"""Serialization: round-trip and deterministic continuation (design 52, 54)."""

from conftest import add, new_state

from gridlab import (
    Move,
    Position,
    Wait,
    build_default_controllers,
    default_engine,
    encode_state,
    restore_json,
    rule_defeat_without_player,
    rule_player_reaches_goal,
    snapshot_json,
    Game,
)
from gridlab import (
    Actor,
    CanPush,
    Goal,
    Inventory,
    Key,
    Mirror,
    Patrol,
    Player,
    Pushable,
    Solid,
    TurnNumber,
)
from gridlab import default_type_registry
from gridlab import PATROL, PLAYER

TYPES = default_type_registry()


def _rich_state():
    state = new_state(with_world=True)
    key = add(state, "key", Key("gold"))
    add(
        state, "p", Position(0, 0), Solid(), CanPush(), Player(),
        Actor(controller=PLAYER, initiative=0), Inventory(items=(key,)),
    )
    add(state, "crate", Position(1, 0), Solid(), Pushable())
    add(
        state, "e", Position(5, 5), Solid(),
        Actor(controller=PATROL, initiative=1),
        Patrol(path=(Position(5, 5), Position(6, 5))),
    )
    add(state, "mirror", Position(8, 8), Solid(), Mirror(target=key))
    return state


def test_round_trip_preserves_state():
    state = _rich_state()

    restored = restore_json(snapshot_json(state))

    assert encode_state(TYPES, restored) == encode_state(TYPES, state)


def test_round_trip_rebuilds_spatial_index():
    state = _rich_state()

    restored = restore_json(snapshot_json(state))

    assert restored.entities_at(Position(0, 0)) == state.entities_at(Position(0, 0))


def _build_game(state):
    engine = default_engine(
        [rule_defeat_without_player(), rule_player_reaches_goal()]
    )
    return Game(state, engine, build_default_controllers())


def _scenario():
    state = new_state(with_world=True)
    player = add(
        state, "p", Position(0, 0), Solid(), CanPush(), Player(),
        Actor(controller=PLAYER, initiative=0),
    )
    add(state, "crate", Position(1, 0), Solid(), Pushable())
    return state, player


def test_deterministic_continuation():
    # Run inputs on the original; run the same inputs from a restored snapshot;
    # the final states and the committed transactions must be identical.
    state, player = _scenario()
    snapshot = snapshot_json(state)

    inputs = [
        Move(player, Position(1, 0)),  # push crate east
        Move(player, Position(1, 1)),
        Wait(player),
    ]

    original = _build_game(state)
    original_txns = []

    for request in inputs:
        result = original.step(request)
        original_txns.extend(result.context.transactions)

    restored_state = restore_json(snapshot)
    replayed = _build_game(restored_state)
    replayed_txns = []

    for request in inputs:
        result = replayed.step(request)
        replayed_txns.extend(result.context.transactions)

    assert encode_state(TYPES, restored_state) == encode_state(TYPES, state)
    assert original_txns == replayed_txns
