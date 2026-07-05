from __future__ import annotations

from gridlab.core.actions import Action, ActionType
from gridlab.core.environment import Environment

from conftest import make_instance

PATROL_RULES = [
    {
        "id": "patrol_propose_move",
        "trigger": {"stage": "collect_autonomous_intents"},
        "conditions": [
            {"name": "subject_has_component", "params": {"component": "PeriodicActor"}},
            {"name": "turn_matches_period"},
        ],
        "effects": [{"name": "propose_move_in_direction"}],
    },
    {
        "id": "patrol_reverse_when_blocked",
        "trigger": {"event": "movement_blocked"},
        "conditions": [{"name": "subject_has_tag", "params": {"tag": "patrol"}}],
        "effects": [{"name": "reverse_direction"}],
    },
]


def _enemy(env, tag="enemy"):
    return env.world.first_with_tag(tag)


def test_periodic_actor_moves_every_other_turn(patrol_env):
    cols = []
    for _ in range(4):
        patrol_env.step(Action.of(ActionType.WAIT))
        cols.append(_enemy(patrol_env).position.col)
    # period=2, offset=0: acts on turns 2 and 4 only.
    assert cols == [1, 2, 2, 3]


def test_patrol_reverses_when_blocked():
    scenario = {
        "name": "reverse",
        "seed": 1,
        "map": {
            "legend": {"#": {"terrain": "wall"}, ".": {"terrain": "floor"}},
            "layout": ["#####", "#@.E#", "#####"],
        },
        "entities": {
            "templates": {
                "player": {"tags": ["player"], "glyph": "@", "components": {"Blocking": {"enabled": True}}},
                "enemy": {
                    "tags": ["enemy", "patrol"],
                    "glyph": "E",
                    "components": {
                        "Blocking": {"enabled": True},
                        "Direction": {"value": "east"},
                        "PeriodicActor": {"period": 1, "offset": 0},
                    },
                },
            },
            "placements": {"@": "player", "E": "enemy"},
        },
        "rules": PATROL_RULES,
        "goal": {"type": "agent_at_position", "params": {"position": {"row": 9, "col": 9}}},
    }
    env = Environment(make_instance(scenario))
    env.reset()
    enemy = _enemy(env)
    assert enemy.get("Direction").value.value == "east"
    env.step(Action.of(ActionType.WAIT))  # tries east into wall -> blocked -> reverse
    enemy = _enemy(env)
    assert enemy.position.col == 3  # did not move
    assert enemy.get("Direction").value.value == "west"


def test_conflicting_intents_all_fail():
    scenario = {
        "name": "conflict",
        "seed": 1,
        "conflict_policy": "all_fail",
        "map": {
            "legend": {"#": {"terrain": "wall"}, ".": {"terrain": "floor"}},
            "layout": ["#####", "#A.B#", "#@..#", "#####"],
        },
        "entities": {
            "templates": {
                "player": {"tags": ["player"], "glyph": "@", "components": {"Blocking": {"enabled": True}}},
                "a": {
                    "tags": ["enemy", "patrol"],
                    "glyph": "A",
                    "components": {
                        "Blocking": {"enabled": True},
                        "Direction": {"value": "east"},
                        "PeriodicActor": {"period": 1, "offset": 0},
                    },
                },
                "b": {
                    "tags": ["enemy", "patrol"],
                    "glyph": "B",
                    "components": {
                        "Blocking": {"enabled": True},
                        "Direction": {"value": "west"},
                        "PeriodicActor": {"period": 1, "offset": 0},
                    },
                },
            },
            "placements": {"@": "player", "A": "a", "B": "b"},
        },
        "rules": PATROL_RULES,
        "goal": {"type": "agent_at_position", "params": {"position": {"row": 9, "col": 9}}},
    }
    env = Environment(make_instance(scenario))
    env.reset()
    a_before = env.world.first_with_tag("enemy").position
    env.step(Action.of(ActionType.WAIT))
    # Both wanted (1,2); under ALL_FAIL neither moves and both reverse.
    positions = {e.kind: e.position for e in env.world.entities_with_tag("enemy")}
    assert positions["a"].col == 1 and positions["b"].col == 3
