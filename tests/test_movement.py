from __future__ import annotations

import copy

from gridlab.core.actions import Action, ActionType
from gridlab.core.environment import Environment
from gridlab.core.events import EventType
from gridlab.core.geometry import Position

from conftest import MINIMAL_ROOM, make_instance


def _player_pos(env):
    return env.world.first_with_tag("player").position


def test_valid_move_updates_position_and_facing():
    env = Environment(make_instance(MINIMAL_ROOM))
    env.reset()
    start = _player_pos(env)
    result = env.step(Action.of(ActionType.MOVE_EAST))
    assert _player_pos(env) == Position(row=start.row, col=start.col + 1)
    # Facing follows the last successful move.
    assert env.world.first_with_tag("player").get("Direction").value.value == "east"
    assert not result.metrics.invalid_action


def test_move_into_wall_is_invalid_but_not_an_error():
    scenario = copy.deepcopy(MINIMAL_ROOM)
    # Player starts adjacent to the west wall.
    scenario["map"]["layout"] = ["###", "#@#", "###"]
    scenario["goal"]["params"]["position"] = {"row": 1, "col": 1}
    env = Environment(make_instance(scenario))
    env.reset()
    result = env.step(Action.of(ActionType.MOVE_WEST))
    assert result.metrics.invalid_action
    assert _player_pos(env) == Position(row=1, col=1)  # did not move
    assert any(e.type is EventType.ACTION_REJECTED for e in result.events)


def test_move_out_of_bounds_rejected():
    scenario = copy.deepcopy(MINIMAL_ROOM)
    scenario["map"]["layout"] = ["@."]  # no border; player at edge
    scenario["map"]["legend"] = {".": {"terrain": "floor"}}
    scenario["goal"]["params"]["position"] = {"row": 0, "col": 1}
    env = Environment(make_instance(scenario))
    env.reset()
    result = env.step(Action.of(ActionType.MOVE_NORTH))
    assert result.metrics.invalid_action


def test_wait_is_valid_and_counted():
    env = Environment(make_instance(MINIMAL_ROOM))
    env.reset()
    result = env.step(Action.of(ActionType.WAIT))
    assert not result.metrics.invalid_action
    assert result.metrics.wait
    assert env.metrics.wait_count == 1


def test_blocked_by_solid_entity():
    scenario = copy.deepcopy(MINIMAL_ROOM)
    scenario["map"]["layout"] = ["####", "#@B#", "####"]
    scenario["entities"]["templates"]["block"] = {
        "tags": ["block"],
        "glyph": "B",
        "components": {"Blocking": {"enabled": True}},
    }
    scenario["entities"]["placements"]["B"] = "block"
    scenario["goal"]["params"]["position"] = {"row": 1, "col": 2}
    env = Environment(make_instance(scenario))
    env.reset()
    result = env.step(Action.of(ActionType.MOVE_EAST))
    assert result.metrics.invalid_action
    assert _player_pos(env) == Position(row=1, col=1)
