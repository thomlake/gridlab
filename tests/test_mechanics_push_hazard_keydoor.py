"""Push, hazard, and key/door mechanic behavior (design doc §18.1, §18.2, §18.7)."""

import pytest

from gridlab.engine import Game
from gridlab.entity import Entity, Health, Solid
from gridlab.goals import ReachExitGoal
from gridlab.mechanic import Mechanic
from gridlab.mechanics.hazard import Hazard, HazardMechanic
from gridlab.mechanics.keydoor import Door, Key, Keyring, KeyDoorMechanic
from gridlab.mechanics.push import CanPush, Pushable, PushMechanic
from gridlab.types import Action, Move, Position
from gridlab.world import SolidOccupancyError, WorldState

from tests.support import make_terrain, solid


def game(entities, mechanics, *, width, height, walls=(), exit_at=None, player_id=1):
    entity_map = {e.id: e for e in entities}
    w = WorldState(
        width=width,
        height=height,
        terrain=make_terrain(width, height, walls),
        entities=entity_map,
        player_id=player_id,
    )
    goal = ReachExitGoal(exit_at) if exit_at is not None else ReachExitGoal(Position(-1, -1))
    return Game(w, mechanics=mechanics, goal=goal)


# --- Push -----------------------------------------------------------------

def player_with_push(eid, pos):
    return Entity(eid, pos, {Solid: Solid(), CanPush: CanPush(frozenset({"normal"}))})


def test_push_moves_block_and_player_atomically():
    p = player_with_push(1, Position(0, 0))
    block = Entity(2, Position(1, 0), {Solid: Solid(), Pushable: Pushable()})
    g = game([p, block], [PushMechanic()], width=4, height=1)

    g.step(Action.MOVE_EAST)
    assert p.position == Position(1, 0)
    assert block.position == Position(2, 0)


def test_push_blocked_when_block_has_nowhere_to_go():
    p = player_with_push(1, Position(0, 0))
    block = Entity(2, Position(1, 0), {Solid: Solid(), Pushable: Pushable()})
    # wall behind the block
    g = game([p, block], [PushMechanic()], width=3, height=1, walls=[Position(2, 0)])

    result = g.step(Action.MOVE_EAST)
    assert p.position == Position(0, 0)  # atomic failure: nobody moved
    assert block.position == Position(1, 0)
    assert g.invalid_external_action_count == 1


def test_push_requires_compatible_class():
    # Actor can only push "heavy"; block is "normal".
    p = Entity(1, Position(0, 0), {Solid: Solid(), CanPush: CanPush(frozenset({"heavy"}))})
    block = Entity(2, Position(1, 0), {Solid: Solid(), Pushable: Pushable("normal")})
    g = game([p, block], [PushMechanic()], width=4, height=1)

    g.step(Action.MOVE_EAST)
    assert p.position == Position(0, 0)  # blocked by the immovable-to-us block
    assert block.position == Position(1, 0)


# --- Hazard ---------------------------------------------------------------

def test_hazard_damages_on_enter():
    p = Entity(1, Position(0, 0), {Solid: Solid(), Health: Health(3, 3)})
    spikes = Entity(2, Position(1, 0), {Hazard: Hazard(damage=1)})
    g = game([p, spikes], [HazardMechanic()], width=4, height=1)

    g.step(Action.MOVE_EAST)
    assert p.position == Position(1, 0)
    assert p.get(Health).current == 2  # one hit on entry, not two


def test_hazard_damages_for_remaining_at_end_of_turn():
    p = Entity(1, Position(1, 0), {Solid: Solid(), Health: Health(3, 3)})
    spikes = Entity(2, Position(1, 0), {Hazard: Hazard(damage=1)})
    g = game([p, spikes], [HazardMechanic()], width=4, height=1)

    # Player starts on spikes and waits: no entry this turn, so end-of-turn ticks.
    g.step(Action.WAIT)
    assert p.get(Health).current == 2
    g.step(Action.WAIT)
    assert p.get(Health).current == 1


def test_hazard_ignored_when_disabled():
    p = Entity(1, Position(0, 0), {Solid: Solid(), Health: Health(3, 3)})
    spikes = Entity(2, Position(1, 0), {Hazard: Hazard(damage=1, enabled=False)})
    g = game([p, spikes], [HazardMechanic()], width=4, height=1)

    g.step(Action.MOVE_EAST)
    assert p.get(Health).current == 3


# --- Keys and doors -------------------------------------------------------

def door_entity(eid, pos, key_type, consume=True):
    return Entity(eid, pos, {Solid: Solid(), Door: Door(key_type=key_type, consume_key=consume)})


def test_key_collected_on_enter():
    p = Entity(1, Position(0, 0), {Solid: Solid(), Keyring: Keyring()})
    key = Entity(2, Position(1, 0), {Key: Key("red")})
    g = game([p, key], [KeyDoorMechanic()], width=4, height=1)

    g.step(Action.MOVE_EAST)
    assert p.get(Keyring).counts == {"red": 1}
    assert 2 not in g.state.entities  # key consumed from the world


def test_locked_door_opens_and_consumes_key_atomically():
    p = Entity(1, Position(0, 0), {Solid: Solid(), Keyring: Keyring({"red": 1})})
    door = door_entity(2, Position(1, 0), "red")
    g = game([p, door], [KeyDoorMechanic()], width=4, height=1)

    g.step(Action.MOVE_EAST)
    assert p.position == Position(1, 0)  # moved through
    assert door.get(Door).open
    assert not door.get(Solid).enabled
    assert p.get(Keyring).counts == {"red": 0}


def test_locked_door_blocks_without_key():
    p = Entity(1, Position(0, 0), {Solid: Solid(), Keyring: Keyring()})
    door = door_entity(2, Position(1, 0), "red")
    g = game([p, door], [KeyDoorMechanic()], width=4, height=1)

    result = g.step(Action.MOVE_EAST)
    assert p.position == Position(0, 0)  # blocked
    assert not door.get(Door).open
    assert g.invalid_external_action_count == 1


def test_keyless_door_opens_on_traversal():
    p = Entity(1, Position(0, 0), {Solid: Solid()})
    door = door_entity(2, Position(1, 0), key_type=None)
    g = game([p, door], [KeyDoorMechanic()], width=4, height=1)

    g.step(Action.MOVE_EAST)
    assert p.position == Position(1, 0)
    assert door.get(Door).open


# --- §7.3 negative test: override without a disable effect ----------------

class BuggyOverrideMechanic(Mechanic):
    """Overrides occupancy of the entity ahead but never disables its solid.

    This is precisely the mistake the §7.3 commit assertion is meant to catch.
    """

    def expand(self, *, view, context, request, proposal) -> None:
        if not isinstance(request.action, Move):
            return
        actor = view.entity(request.actor_id)
        target = actor.position.step(request.action.direction)
        occupant = view.solid_at(target)
        if occupant is not None:
            proposal.occupancy_overrides.add(occupant)


def test_override_without_disable_trips_solid_occupancy_assertion():
    p = solid(1, Position(0, 0))
    wall = solid(2, Position(1, 0))
    g = game([p, wall], [BuggyOverrideMechanic()], width=4, height=1)

    with pytest.raises(SolidOccupancyError):
        g.step(Action.MOVE_EAST)
