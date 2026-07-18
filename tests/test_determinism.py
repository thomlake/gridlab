"""Replay determinism (design doc §21, §23.7).

Given the same initial state, seed, and action sequence, the environment must
reproduce requests, proposals, outcomes, goal evaluations, rewards, and final
state. We build a fresh world each run (entities are mutable) and compare two
independent runs.
"""

from gridlab.engine import Game
from gridlab.entity import Entity, Health, Solid
from gridlab.goals import CompositeGoal, PlayerDeathFail, ReachExitGoal
from gridlab.mechanics.hazard import Hazard, HazardMechanic
from gridlab.mechanics.keydoor import Door, Key, Keyring, KeyDoorMechanic
from gridlab.mechanics.patrol import Patrol, PatrolMechanic
from gridlab.mechanics.push import CanPush, Pushable, PushMechanic
from gridlab.observer import Observer
from gridlab.types import Action, Direction, Position
from gridlab.world import WorldState

from tests.support import make_terrain

ACTIONS = [
    Action.MOVE_SOUTH,  # step toward the key
    Action.MOVE_SOUTH,
    Action.MOVE_NORTH,
    Action.MOVE_EAST,  # push the block
    Action.MOVE_EAST,
    Action.WAIT,
]


def build_game() -> tuple[Game, Observer]:
    player = Entity(
        1,
        Position(0, 0),
        {Solid: Solid(), CanPush: CanPush(frozenset({"normal"})), Keyring: Keyring(), Health: Health(5, 5)},
    )
    block = Entity(2, Position(1, 0), {Solid: Solid(), Pushable: Pushable()})
    patrol = Entity(3, Position(4, 2), {Solid: Solid(), Patrol: Patrol(Direction.WEST)})
    hazard = Entity(4, Position(0, 2), {Hazard: Hazard(damage=1)})
    key = Entity(5, Position(0, 1), {Key: Key("red")})
    door = Entity(6, Position(3, 0), {Solid: Solid(), Door: Door(key_type="red")})

    world = WorldState(
        width=6,
        height=3,
        terrain=make_terrain(6, 3),
        entities={e.id: e for e in [player, block, patrol, hazard, key, door]},
        player_id=1,
    )
    game = Game(
        world,
        mechanics=[PushMechanic(), KeyDoorMechanic(), HazardMechanic(), PatrolMechanic()],
        goal=CompositeGoal([ReachExitGoal(Position(5, 0)), PlayerDeathFail()]),
        seed=1234,
    )
    observer = Observer(
        component_fields={Solid: ("enabled",), Health: ("current",), Door: ("open",)}
    )
    return game, observer


def run(actions):
    game, observer = build_game()
    steps = []
    for action in actions:
        result = game.step(action)
        # Observations are a standalone view over game.state; include them in the
        # determinism signature so replay covers what the agent would perceive.
        steps.append((result.reward, result.terminated, result.success, observer.observe(game.state)))
        if result.terminated:
            break

    # Full per-wave outcome trace across the whole episode.
    outcome_trace = [
        [(o.succeeded, o.failure_reason) for o in record.outcomes]
        for context in game.contexts
        for record in context.trace
    ]
    final_positions = {eid: game.state.entities[eid].position for eid in sorted(game.state.entities)}
    return steps, outcome_trace, final_positions


def test_two_runs_are_identical():
    steps_a, trace_a, positions_a = run(ACTIONS)
    steps_b, trace_b, positions_b = run(ACTIONS)

    assert steps_a == steps_b
    assert trace_a == trace_b  # requests -> proposals -> outcomes reproduce
    assert positions_a == positions_b
    assert trace_a  # sanity: the episode actually produced waves


def test_final_observation_matches_across_runs():
    steps_a, _, _ = run(ACTIONS)
    steps_b, _, _ = run(ACTIONS)
    # Compare the full observation objects of the last step.
    assert steps_a[-1][3] == steps_b[-1][3]
