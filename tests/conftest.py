"""Shared test fixtures and helpers."""

from __future__ import annotations

import pytest

from gridlab.config.loader import load_bundled_scenario, load_scenario
from gridlab.config.schema import GameInstance
from gridlab.core.actions import Action, ActionType
from gridlab.core.environment import Environment


def make_instance(scenario: dict) -> GameInstance:
    """Build a GameInstance from an inline scenario dict (same schema as YAML)."""
    return load_scenario(scenario)


def move(action_type: ActionType) -> Action:
    return Action.of(action_type)


@pytest.fixture
def patrol_instance() -> GameInstance:
    return load_bundled_scenario("switch_door_patrol")


@pytest.fixture
def patrol_env(patrol_instance) -> Environment:
    env = Environment(patrol_instance)
    env.reset()
    return env


# A minimal open-room scenario: 5x5 with a border wall and a centered player.
MINIMAL_ROOM = {
    "name": "room",
    "seed": 1,
    "turn_limit": 100,
    "map": {
        "legend": {"#": {"terrain": "wall"}, ".": {"terrain": "floor"}},
        "layout": [
            "#####",
            "#...#",
            "#.@.#",
            "#...#",
            "#####",
        ],
    },
    "entities": {
        "templates": {
            "player": {
                "tags": ["player"],
                "glyph": "@",
                "components": {"Blocking": {"enabled": True}, "Direction": {"value": "east"}},
            },
        },
        "placements": {"@": "player"},
    },
    "goal": {"type": "agent_at_position", "params": {"position": {"row": 1, "col": 1}}},
}
