from __future__ import annotations

import copy

from gridlab.core.environment import Environment

from conftest import MINIMAL_ROOM, make_instance


def _find(observation, kind):
    for cell in observation.cells:
        for entity in cell.occupants:
            if entity.kind == kind:
                return entity
    return None


def test_goal_positions_exposed(patrol_env):
    from gridlab.core.geometry import Position

    obs = patrol_env.observe()
    # switch_door_patrol's goal is reach row 1, col 6 (behind the door).
    assert Position(row=1, col=6) in obs.goal_positions


def test_privileged_fields_hidden(patrol_env):
    obs = patrol_env.observe()
    enemy = _find(obs, "patrol_enemy")
    assert enemy is not None
    periodic = next(c for c in enemy.components if c.kind == "PeriodicActor")
    # The schedule is hidden; the component's presence is not.
    assert "period" not in periodic.fields
    assert "offset" not in periodic.fields


def test_radius_field_marks_unseen_unknown():
    scenario = copy.deepcopy(MINIMAL_ROOM)
    scenario["observation"] = {"mode": "radius", "radius": 1, "unseen": "unknown"}
    env = Environment(make_instance(scenario))
    result = env.reset()
    obs = result.observation
    # Player at (2,2); a corner like (0,0) is outside the radius-1 field.
    from gridlab.core.geometry import Position

    corner = obs.cell_at(Position(row=0, col=0))
    assert corner is not None and corner.known is False
    assert corner.terrain_type == "unknown"
    near = obs.cell_at(Position(row=2, col=3))
    assert near is not None and near.known is True


def test_radius_field_omit_drops_cells():
    scenario = copy.deepcopy(MINIMAL_ROOM)
    scenario["observation"] = {"mode": "radius", "radius": 1, "unseen": "omit"}
    env = Environment(make_instance(scenario))
    result = env.reset()
    from gridlab.core.geometry import Position

    assert result.observation.cell_at(Position(row=0, col=0)) is None


def test_available_actions_reflect_enabled(patrol_env):
    obs = patrol_env.observe()
    values = {a.value for a in obs.available_actions}
    assert "wait" in values and "move_east" in values
