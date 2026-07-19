"""Turns: actor order, turn history, and scheduled vs immediate mechanics."""

from conftest import add, new_state

from gridlab import (
    Move,
    Position,
    Wait,
    build_default_controllers,
    default_engine,
    Game,
)
from gridlab import Actor, Mirror, Patrol, Player, Solid
from gridlab import MIRROR_ENEMY, PATROL, PLAYER


def _game(state):
    return Game(state, default_engine([]), build_default_controllers())


def test_actor_order_by_initiative():
    state = new_state(with_world=True)
    player = add(
        state, "p", Position(0, 0), Solid(), Player(),
        Actor(controller=PLAYER, initiative=0),
    )
    enemy = add(
        state, "e", Position(9, 9), Solid(),
        Actor(controller=PATROL, initiative=5),
    )
    game = _game(state)

    result = game.step(Wait(player))

    # WORLD turn-advance is recorded first, then actors in initiative order.
    actor_order = [a.actor for a in result.context.activations]
    assert actor_order.index(player) < actor_order.index(enemy)


def test_turn_context_records_transactions():
    state = new_state(with_world=True)
    player = add(
        state, "p", Position(0, 0), Solid(), Player(),
        Actor(controller=PLAYER, initiative=0),
    )
    game = _game(state)

    result = game.step(Move(player, Position(1, 0)))

    # At least the turn-number advance and the player's move committed.
    assert len(result.context.transactions) >= 2


def test_scheduled_mirror_enemy_uses_turn_history():
    state = new_state(with_world=True)
    player = add(
        state, "p", Position(2, 2), Solid(), Player(),
        Actor(controller=PLAYER, initiative=0),
    )
    enemy = add(
        state, "e", Position(6, 6), Solid(),
        Actor(controller=MIRROR_ENEMY, initiative=1),
    )
    game = _game(state)

    game.step(Move(player, Position(3, 2)))  # player moves east (+1, 0)

    # The enemy, acting later, reflects the player's move: it moves west.
    assert state.position_of(enemy) == Position(5, 6)


def test_immediate_mirror_object_moves_within_player_activation():
    state = new_state(with_world=True)
    player = add(
        state, "p", Position(2, 2), Solid(), Player(),
        Actor(controller=PLAYER, initiative=0),
    )
    # A mirror *object* has no Actor; it reacts inside the player's activation.
    mirror = add(state, "m", Position(6, 6), Solid(), Mirror(target=player))
    game = _game(state)

    game.step(Move(player, Position(3, 2)))

    assert state.position_of(mirror) == Position(5, 6)


def test_patrol_advances_along_path():
    state = new_state(with_world=True)
    player = add(
        state, "p", Position(0, 0), Solid(), Player(),
        Actor(controller=PLAYER, initiative=0),
    )
    # A patrol path is a closed loop of adjacent tiles.
    path = (Position(4, 0), Position(5, 0))
    enemy = add(
        state, "e", Position(4, 0), Solid(),
        Actor(controller=PATROL, initiative=1), Patrol(path=path),
    )
    game = _game(state)

    game.step(Wait(player))
    assert state.position_of(enemy) == Position(5, 0)

    game.step(Wait(player))
    assert state.position_of(enemy) == Position(4, 0)  # wraps around

    game.step(Wait(player))
    assert state.position_of(enemy) == Position(5, 0)
