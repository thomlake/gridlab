from __future__ import annotations

import pytest

from gridlab.core.actions import Action, ActionType
from gridlab.core.environment import Environment
from gridlab.core.errors import RuleExecutionError

from conftest import make_instance


def test_switch_opens_door(patrol_env):
    door = patrol_env.world.first_with_tag("blue_door")
    assert door.get("Blocking").enabled is True
    patrol_env.step(Action.of(ActionType.MOVE_EAST))  # -> (1,2)
    patrol_env.step(Action.of(ActionType.MOVE_EAST))  # -> (1,3) switch
    switch = patrol_env.world.first_with_tag("blue_switch")
    door = patrol_env.world.first_with_tag("blue_door")
    assert switch.get("ToggleState").active is True
    assert door.get("Blocking").enabled is False


BASE = {
    "name": "ordering",
    "seed": 1,
    "map": {
        "legend": {"#": {"terrain": "wall"}, ".": {"terrain": "floor"}},
        "layout": ["###", "#@#", "###"],
    },
    "entities": {
        "templates": {
            "player": {"tags": ["player"], "glyph": "@", "components": {"Blocking": {"enabled": True}}}
        },
        "placements": {"@": "player"},
    },
    "goal": {"type": "agent_at_position", "params": {"position": {"row": 9, "col": 9}}},
}


def test_rule_priority_orders_effects():
    scenario = dict(BASE)
    scenario["rules"] = [
        {
            "id": "a_low_priority",
            "priority": 1,
            "trigger": {"stage": "begin_turn"},
            "conditions": [{"name": "subject_has_tag", "params": {"tag": "player"}}],
            "effects": [{"name": "set_global", "params": {"key": "winner", "value": "low"}}],
        },
        {
            "id": "b_high_priority",
            "priority": 5,
            "trigger": {"stage": "begin_turn"},
            "conditions": [{"name": "subject_has_tag", "params": {"tag": "player"}}],
            "effects": [{"name": "set_global", "params": {"key": "winner", "value": "high"}}],
        },
    ]
    env = Environment(make_instance(scenario))
    env.reset()
    env.step(Action.of(ActionType.WAIT))
    # Higher priority runs later, so its value wins.
    assert env.world.globals.get("winner") == "high"


def test_cascade_guard_raises():
    scenario = dict(BASE)
    scenario["rules"] = [
        {
            "id": "kickoff",
            "trigger": {"stage": "begin_turn"},
            "conditions": [{"name": "subject_has_tag", "params": {"tag": "player"}}],
            "effects": [{"name": "set_global", "params": {"key": "x", "value": 1}}],
        },
        {
            "id": "loop_forever",
            "trigger": {"event": "global_changed"},
            "effects": [{"name": "set_global", "params": {"key": "x", "value": 1}}],
            "max_firings_per_turn": 100000,
        },
    ]
    env = Environment(make_instance(scenario))
    env.reset()
    with pytest.raises(RuleExecutionError):
        env.step(Action.of(ActionType.WAIT))


def test_max_firings_per_turn_guard():
    scenario = dict(BASE)
    scenario["rules"] = [
        {
            "id": "kickoff",
            "trigger": {"stage": "begin_turn"},
            "conditions": [{"name": "subject_has_tag", "params": {"tag": "player"}}],
            "effects": [{"name": "set_global", "params": {"key": "x", "value": 1}}],
        },
        {
            "id": "limited",
            "trigger": {"event": "global_changed"},
            "effects": [{"name": "set_global", "params": {"key": "x", "value": 1}}],
            "max_firings_per_turn": 3,
        },
    ]
    env = Environment(make_instance(scenario))
    env.reset()
    with pytest.raises(RuleExecutionError, match="max_firings_per_turn"):
        env.step(Action.of(ActionType.WAIT))
