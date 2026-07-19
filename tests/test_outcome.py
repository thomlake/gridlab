"""Outcomes: termination immediately after the causal commit (design 54)."""

from conftest import add, new_state

from gridlab import (
    Move,
    Position,
    default_engine,
    rule_defeat_without_player,
    rule_out_of_moves,
    rule_player_reaches_goal,
    run_activation,
)
from gridlab import (
    Actor,
    Goal,
    Hazard,
    Health,
    Player,
    PressurePlate,
    RemainingMoves,
    Solid,
)
from gridlab import WORLD


def _engine():
    return default_engine(
        [rule_defeat_without_player(), rule_player_reaches_goal()]
    )


def test_victory_on_reaching_goal():
    state = new_state(with_world=True)
    player = add(state, "p", Position(1, 1), Solid(), Player())
    add(state, "goal", Position(2, 1), Goal())

    result = run_activation(_engine(), state, Move(player, Position(2, 1)))

    assert result.outcome is not None
    assert result.outcome.kind == "victory"


def test_defeat_on_hazard_death():
    state = new_state(with_world=True)
    player = add(state, "p", Position(1, 1), Solid(), Player(), Health(1, 1))
    add(state, "spikes", Position(2, 1), Hazard(damage=5))

    result = run_activation(_engine(), state, Move(player, Position(2, 1)))

    assert result.outcome is not None
    assert result.outcome.kind == "defeat"
    assert not state.exists(player)


def test_out_of_moves_defeat():
    state = new_state(with_world=True)
    state.set_component(WORLD, RemainingMoves(0))
    player = add(state, "p", Position(1, 1), Solid(), Player())
    engine = default_engine([rule_out_of_moves()])

    result = run_activation(engine, state, Move(player, Position(2, 1)))

    assert result.outcome is not None
    assert result.outcome.details["reason"] == "out_of_moves"


def test_terminal_outcome_skips_reactions():
    # Goal and plate share a tile: reaching the goal ends the game, so the
    # plate reaction from that same transaction must not run.
    state = new_state(with_world=True)
    player = add(state, "p", Position(1, 1), Solid(), Player())
    add(state, "goal", Position(2, 1), Goal())
    plate = add(state, "plate", Position(2, 1), PressurePlate(False))

    result = run_activation(_engine(), state, Move(player, Position(2, 1)))

    assert result.outcome.kind == "victory"
    assert not state.get_component(plate, PressurePlate).active
