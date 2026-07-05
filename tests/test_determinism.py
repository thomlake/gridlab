from __future__ import annotations

from gridlab.core.actions import Action, ActionType
from gridlab.core.environment import Environment
from gridlab.trace.recorder import record_episode
from gridlab.trace.replay import branch_from, verify_action_replay

ACTIONS = [
    ActionType.MOVE_EAST,
    ActionType.WAIT,
    ActionType.MOVE_EAST,
    ActionType.MOVE_SOUTH,
    ActionType.WAIT,
    ActionType.MOVE_NORTH,
    ActionType.MOVE_EAST,
]


def _run(instance):
    env = Environment(instance)
    reset = env.reset()
    hashes = [reset.state_hash]
    events = []
    rewards = []
    for a in ACTIONS:
        result = env.step(Action.of(a))
        hashes.append(result.state_hash)
        events.append([e.model_dump(mode="json") for e in result.events])
        rewards.append(result.reward)
        if result.terminated or result.truncated:
            break
    return hashes, events, rewards


def test_same_seed_same_run(patrol_instance):
    a = _run(patrol_instance)
    b = _run(patrol_instance)
    assert a == b


def test_action_replay_verifies(patrol_instance):
    trace = record_episode(patrol_instance, [Action.of(a) for a in ACTIONS])
    verify_action_replay(trace)  # raises ReplayMismatchError on divergence


def test_snapshot_restore_and_continue(patrol_instance):
    env = Environment(patrol_instance)
    env.reset()
    env.step(Action.of(ActionType.MOVE_EAST))
    snapshot = env.snapshot()

    tail = [ActionType.MOVE_EAST, ActionType.WAIT, ActionType.MOVE_EAST]
    first = [env.step(Action.of(a)).state_hash for a in tail]

    second = [r.state_hash for r in branch_from(env, snapshot, [Action.of(a) for a in tail])]
    assert first == second


def test_snapshot_restore_matches_fresh_run(patrol_instance):
    # Restoring a snapshot then stepping equals a fresh run from reset.
    fresh = Environment(patrol_instance)
    fresh.reset()
    fresh_hashes = [fresh.step(Action.of(a)).state_hash for a in (ActionType.MOVE_EAST, ActionType.MOVE_EAST)]

    env = Environment(patrol_instance)
    env.reset()
    snap = env.snapshot()
    restored = branch_from(env, snap, [Action.of(a) for a in (ActionType.MOVE_EAST, ActionType.MOVE_EAST)])
    assert [r.state_hash for r in restored] == fresh_hashes
