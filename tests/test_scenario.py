from __future__ import annotations

from gridlab.core.actions import Action, ActionType
from gridlab.core.environment import Environment


def test_switch_door_patrol_solved(patrol_instance):
    env = Environment(patrol_instance)
    reset = env.reset()
    assert not reset.terminated

    result = None
    for _ in range(5):
        result = env.step(Action.of(ActionType.MOVE_EAST))

    assert result.terminated
    assert not result.truncated
    assert result.reward == 1.0
    assert env.metrics.success is True
    # Reference solution: 5 east moves.
    assert env.metrics.action_count == 5


def test_episode_truncates_at_turn_limit(patrol_instance):
    inst = patrol_instance.model_copy(update={"turn_limit": 3})
    env = Environment(inst)
    env.reset()
    results = [env.step(Action.of(ActionType.WAIT)) for _ in range(3)]
    assert results[-1].truncated
    assert not results[-1].terminated


def test_cannot_step_after_termination(patrol_instance):
    import pytest

    from gridlab.core.errors import GridlabError

    env = Environment(patrol_instance)
    env.reset()
    for _ in range(5):
        env.step(Action.of(ActionType.MOVE_EAST))
    with pytest.raises(GridlabError):
        env.step(Action.of(ActionType.WAIT))
