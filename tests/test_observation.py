"""Observation boundaries and deterministic rendering (design doc §20, §23.6)."""

from gridlab.engine import Game
from gridlab.entity import Entity, Solid
from gridlab.goals import ReachExitGoal
from gridlab.mechanics.switch import Switch, SwitchTarget
from gridlab.observer import Observer
from gridlab.render import render_ascii, render_text
from gridlab.types import Action, Position
from gridlab.world import WorldState

from tests.support import make_terrain, solid


def _world(entities, width, height, walls=()):
    return WorldState(
        width=width,
        height=height,
        terrain=make_terrain(width, height, walls),
        entities={e.id: e for e in entities},
        player_id=1,
    )


def test_hidden_component_fields_never_appear():
    player = solid(1, Position(0, 0))
    switch = Entity(
        2,
        Position(2, 0),
        {Switch: Switch("step", targets=(SwitchTarget(3, Solid, "enabled", False, True),), active=False)},
    )
    world = _world([player, switch], 4, 1)
    # Expose only Switch.active — targets stay hidden; Solid is not exposed at all.
    observer = Observer(component_fields={Switch: ("active",)})

    obs = observer.observe(world)
    switch_obs = next(e for e in obs.entities if e.id == 2)
    assert switch_obs.components == {"Switch": {"active": False}}
    assert "targets" not in switch_obs.components["Switch"]

    player_obs = next(e for e in obs.entities if e.id == 1)
    assert player_obs.components == {}  # Solid not in policy -> invisible


def test_local_radius_limits_visible_entities():
    player = solid(1, Position(0, 0))
    near = solid(2, Position(1, 0))
    far = solid(3, Position(5, 0))
    world = _world([player, near, far], 6, 1)
    observer = Observer(local_radius=1)

    ids = {e.id for e in observer.observe(world).entities}
    assert ids == {1, 2}  # far entity outside the window


def test_observing_state_after_step_reflects_final_state():
    player = solid(1, Position(0, 0))
    world = _world([player], 5, 1)
    observer = Observer(component_fields={Solid: ("enabled",)})
    game = Game(world, mechanics=[], goal=ReachExitGoal(Position(4, 0)))

    game.step(Action.MOVE_EAST)
    # The observer is applied to the game's state after stepping (it is not
    # owned by the Game).
    obs = observer.observe(game.state)
    player_obs = next(e for e in obs.entities if e.id == 1)
    assert player_obs.position == Position(1, 0)


def test_render_ascii_is_deterministic_and_reads_the_grid():
    player = solid(1, Position(0, 0))
    other = solid(2, Position(2, 0))
    world = _world([player, other], 4, 1, walls=[Position(3, 0)])
    observer = Observer()

    obs = observer.observe(world)
    art = render_ascii(obs)
    assert art == "@.o#"
    assert render_ascii(obs) == art  # stable


def test_render_text_is_stable():
    player = solid(1, Position(0, 0))
    world = _world([player], 3, 1)
    obs = Observer().observe(world)
    assert render_text(obs) == render_text(obs)
    assert "player" in render_text(obs)
