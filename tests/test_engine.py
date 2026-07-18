"""End-to-end turn loop with goals, no mechanics yet (design doc §14–16, §19)."""

from gridlab.engine import Game
from gridlab.entity import Entity, Health, Solid
from gridlab.goals import CompositeGoal, PlayerDeathFail, ReachExitGoal
from gridlab.types import Action, Position

from tests.support import solid, world


def corridor(length: int) -> Game:
    player = solid(1, Position(0, 0))
    w = world(length, 1, [player])
    return Game(w, mechanics=[], goal=ReachExitGoal(Position(length - 1, 0)))


def test_move_to_exit_terminates_with_success_and_reward():
    game = corridor(5)
    rewards = []
    for _ in range(4):
        result = game.step(Action.MOVE_EAST)
        rewards.append(result.reward)

    assert rewards == [0.0, 0.0, 0.0, 1.0]
    assert result.terminated and result.success
    assert game.state.player().position == Position(4, 0)
    assert game.external_action_count == 4
    assert game.invalid_external_action_count == 0


def test_blocked_move_counts_as_invalid_external_action():
    # Player boxed against a wall entity to the east.
    player = solid(1, Position(1, 1))
    wall = solid(2, Position(2, 1))
    w = world(3, 3, [player, wall])
    game = Game(w, mechanics=[], goal=ReachExitGoal(Position(0, 0)))

    result = game.step(Action.MOVE_EAST)
    assert not result.terminated
    assert game.state.player().position == Position(1, 1)  # did not move
    assert game.invalid_external_action_count == 1


def test_wait_is_a_valid_noop():
    game = corridor(5)
    result = game.step(Action.WAIT)
    assert not result.terminated
    assert game.invalid_external_action_count == 0
    assert game.state.player().position == Position(0, 0)


def test_player_death_terminates_as_failure():
    player = Entity(1, Position(0, 0), {Solid: Solid(), Health: Health(0, 3)})
    w = world(3, 1, [player])
    game = Game(
        w,
        mechanics=[],
        goal=CompositeGoal([ReachExitGoal(Position(2, 0)), PlayerDeathFail()]),
    )

    result = game.step(Action.WAIT)
    assert result.terminated and not result.success
    assert result.reward == -1.0
