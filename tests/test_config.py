"""Tests for the YAML level loader (gridlab.config)."""

from pathlib import Path

import pytest
import yaml

from gridlab.config import (
    EntityConfig,
    LevelConfig,
    build_game,
    load_game,
    load_world,
)
from gridlab.entity import Health, Kind, Solid
from gridlab.mechanics.keydoor import Door, Key, Keyring
from gridlab.mechanics.patrol import Patrol
from gridlab.mechanics.push import CanPush, Pushable
from gridlab.mechanics.switch import AllActiveGroup, Switch
from gridlab.types import Action, Direction, Position

DEMO_YAML = Path(__file__).parents[1] / "examples" / "demo.yaml"


def test_loads_demo_level_from_file():
    game = load_game(DEMO_YAML).game
    world = game.state

    assert (world.width, world.height) == (6, 3)
    assert world.player_id == 1

    # Grid entities are assigned ids in row-major order.
    player = world.entities[1]
    assert player.position == Position(0, 0)
    assert player.get(Kind).name == "player"
    assert player.has(Solid) and player.has(CanPush) and player.has(Keyring)
    assert player.get(Health).maximum == 3

    block = world.entities[2]
    assert block.position == Position(1, 0)
    assert block.has(Pushable) and block.get(Kind).name == "block"

    door = world.entities[3]
    assert door.position == Position(3, 0)
    assert door.get(Door).key_type == "red"  # recipe override applied

    key = world.entities[4]
    assert key.get(Key).key_type == "red"

    patrol = world.entities[6]
    assert patrol.get(Patrol).direction == Direction.WEST  # enum coerced from name


def test_grid_dimensions_inferred_when_size_omitted():
    loaded = load_world(LevelConfig.from_dict({"grid": "@.#\n..."}))
    assert (loaded.world.width, loaded.world.height) == (3, 2)
    assert loaded.world.terrain_at(Position(2, 0)).kind == "wall"


def test_positionless_and_colocated_entities():
    # A weight switch and a block share tile (1, 0); a logical group is
    # positionless and references the switch by name.
    config = {
        "size": [3, 1],
        "grid": "@..",
        "entities": [
            {
                "name": "plate",
                "kind": "switch",
                "position": [1, 0],
                "components": {"Switch": {"activation": "weight"}},
            },
            {"kind": "block", "position": [1, 0]},
            {
                "name": "group",
                "position": None,
                "components": {"AllActiveGroup": {"members": ["plate"]}},
            },
        ],
    }
    loaded = load_world(LevelConfig.from_dict(config))
    world = loaded.world

    # Two entities occupy (1, 0) — co-location is allowed (only the block is solid).
    assert set(world.entities_at[Position(1, 0)]) == {loaded.names["plate"], 3}

    group = world.entities[loaded.names["group"]]
    assert group.position is None
    # The name reference resolved to the plate's id.
    assert group.get(AllActiveGroup).members == (loaded.names["plate"],)
    assert world.entities[loaded.names["plate"]].get(Switch).activation == "weight"


def test_goal_marker_and_entity_reference_resolution():
    config = {
        "size": [3, 1],
        "grid": "@.E",
        "entities": [{"name": "target", "kind": "block", "position": [1, 0]}],
        "goal": {
            "CompositeGoal": [
                {"ReachExitGoal": {"exit": "exit"}},
                {"EntityAtGoal": {"entity": "target", "target": [1, 0]}},
            ]
        },
    }
    game = load_game(yaml.safe_dump(config)).game

    # 'target' already sits on its target tile, so the composite goal terminates
    # successfully on the first evaluation — proving both the marker ('exit') and
    # the entity name reference ('target') resolved correctly.
    result = game.step(Action.WAIT)
    assert result.terminated and result.success


def test_load_from_yaml_string():
    text = """
    size: [2, 1]
    grid: '@.'
    goal: {ReachExitGoal: {exit: [1, 0]}}
    """
    game = load_game(text).game
    assert game.state.player_id == 1


def test_build_game_from_typed_config_without_yaml():
    # The schema can be constructed directly in Python, no YAML involved.
    config = LevelConfig(
        grid="@.E",
        entities=[EntityConfig(name="target", kind="block", position=[1, 0])],
        goal={"EntityAtGoal": {"entity": "target", "target": [1, 0]}},
    )
    game = build_game(config).game
    result = game.step(Action.WAIT)
    assert result.terminated and result.success


def test_unknown_top_level_key_fails():
    # Typos in the schema fail loud instead of being silently ignored.
    with pytest.raises(ValueError, match=r"unknown level config key\(s\): \['grd'\]"):
        LevelConfig.from_dict({"grd": "@", "goal": {}})


def test_unknown_nested_key_fails():
    with pytest.raises(ValueError, match="unknown observer config key"):
        LevelConfig.from_dict({"grid": "@", "observer": {"radius": 2}})


def test_unknown_grid_symbol_fails():
    with pytest.raises(ValueError, match="not in the legend"):
        load_world(LevelConfig.from_dict({"size": [2, 1], "grid": "@Z"}))


def test_requires_exactly_one_player():
    with pytest.raises(ValueError, match="exactly one 'player'"):
        load_world(LevelConfig.from_dict({"size": [2, 1], "grid": "@@"}))

    with pytest.raises(ValueError, match="exactly one 'player'"):
        load_world(LevelConfig.from_dict({"size": [2, 1], "grid": ".."}))


def test_unknown_component_fails():
    config = {
        "size": [2, 1],
        "grid": "@.",
        "entities": [{"kind": "block", "position": [1, 0], "components": {"Bogus": {}}}],
    }
    with pytest.raises(ValueError, match="unknown component"):
        load_world(LevelConfig.from_dict(config))


def test_unknown_mechanic_fails():
    text = """
    size: [2, 1]
    grid: '@.'
    mechanics: [NopeMechanic]
    goal: {ReachExitGoal: {exit: [1, 0]}}
    """
    with pytest.raises(ValueError, match="unknown mechanic"):
        load_game(text)


def test_unresolved_entity_reference_fails():
    config = {
        "size": [2, 1],
        "grid": "@.",
        "entities": [
            {
                "position": None,
                "components": {"AllActiveGroup": {"members": ["missing"]}},
            }
        ],
    }
    with pytest.raises(ValueError, match="unknown entity reference"):
        load_world(LevelConfig.from_dict(config))
