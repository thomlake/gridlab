from __future__ import annotations

from gridlab.core.environment import Environment
from gridlab.core.registry import default_registry
from gridlab.goals.base import GoalSpec, build_goal

from conftest import MINIMAL_ROOM, make_instance


def _goal(spec_dict):
    return build_goal(GoalSpec.model_validate(spec_dict), default_registry())


def test_agent_at_position():
    env = Environment(make_instance(MINIMAL_ROOM))
    env.reset()
    world = env.world  # player at (2,2)
    here = _goal({"type": "agent_at_position", "params": {"position": {"row": 2, "col": 2}}})
    elsewhere = _goal({"type": "agent_at_position", "params": {"position": {"row": 1, "col": 1}}})
    assert here.evaluate(world, world, []).completed
    assert not elsewhere.evaluate(world, world, []).completed


def test_all_of_and_any_of():
    env = Environment(make_instance(MINIMAL_ROOM))
    env.reset()
    world = env.world
    at = {"type": "agent_at_position", "params": {"position": {"row": 2, "col": 2}}}
    not_at = {"type": "agent_at_position", "params": {"position": {"row": 1, "col": 1}}}

    all_of = _goal({"type": "all_of", "params": {"subgoals": [at, not_at]}})
    any_of = _goal({"type": "any_of", "params": {"subgoals": [at, not_at]}})

    assert not all_of.evaluate(world, world, []).completed
    assert any_of.evaluate(world, world, []).completed

    all_true = _goal({"type": "all_of", "params": {"subgoals": [at, at]}})
    assert all_true.evaluate(world, world, []).completed
