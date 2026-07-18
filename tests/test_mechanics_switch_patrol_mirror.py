"""Patrol, mirror, and switch/group behavior (design doc §18.3–18.6)."""

from gridlab.engine import Game
from gridlab.entity import Entity, Solid
from gridlab.goals import ReachExitGoal
from gridlab.mechanics.mirror import Mirror, MirrorMechanic
from gridlab.mechanics.patrol import Patrol, PatrolMechanic, Schedule
from gridlab.mechanics.switch import (
    AllActiveGroup,
    OrderedSwitchGroup,
    Switch,
    SwitchGroupMechanic,
    SwitchMechanic,
    SwitchTarget,
)
from gridlab.types import Action, Axis, Direction, Position
from gridlab.world import WorldState

from tests.support import make_terrain, solid


def sandbox(entities, mechanics, *, width, height, walls=(), player_id=1):
    w = WorldState(
        width=width,
        height=height,
        terrain=make_terrain(width, height, walls),
        entities={e.id: e for e in entities},
        player_id=player_id,
    )
    # A goal that never fires, so we can observe mechanics turn by turn.
    return Game(w, mechanics=mechanics, goal=ReachExitGoal(Position(-1, -1)))


# --- Patrol ---------------------------------------------------------------

def test_patrol_moves_once_per_turn():
    player = solid(1, Position(4, 0))
    patrol = Entity(2, Position(0, 0), {Solid: Solid(), Patrol: Patrol(Direction.EAST)})
    g = sandbox([player, patrol], [PatrolMechanic()], width=5, height=1)

    g.step(Action.WAIT)
    assert patrol.position == Position(1, 0)


def test_patrol_reverses_and_retries_on_block():
    player = solid(1, Position(3, 0))
    patrol = Entity(2, Position(1, 0), {Solid: Solid(), Patrol: Patrol(Direction.EAST)})
    # terrain wall east of the patrol forces a reversal.
    g = sandbox([player, patrol], [PatrolMechanic()], width=4, height=1, walls=[Position(2, 0)])

    g.step(Action.WAIT)
    assert patrol.get(Patrol).direction is Direction.WEST  # reversed
    assert patrol.position == Position(0, 0)  # fallback move succeeded


def test_patrol_schedule_skips_off_phase_turns():
    player = solid(1, Position(4, 0))
    patrol = Entity(
        2,
        Position(0, 0),
        {Solid: Solid(), Patrol: Patrol(Direction.EAST), Schedule: Schedule(period=2, phase=0)},
    )
    g = sandbox([player, patrol], [PatrolMechanic()], width=5, height=1)

    g.step(Action.WAIT)  # turn 0: on phase -> moves
    assert patrol.position == Position(1, 0)
    g.step(Action.WAIT)  # turn 1: off phase -> stays
    assert patrol.position == Position(1, 0)


def test_adjacent_patrols_swap_both_reverse():
    player = solid(1, Position(0, 0))
    a = Entity(2, Position(2, 0), {Solid: Solid(), Patrol: Patrol(Direction.EAST)})
    b = Entity(3, Position(3, 0), {Solid: Solid(), Patrol: Patrol(Direction.WEST)})
    g = sandbox([player, a, b], [PatrolMechanic()], width=6, height=1)

    g.step(Action.WAIT)
    # The swap fails; both reverse and their fallbacks move them apart.
    assert a.get(Patrol).direction is Direction.WEST
    assert b.get(Patrol).direction is Direction.EAST
    assert a.position == Position(1, 0)
    assert b.position == Position(4, 0)


# --- Mirror ---------------------------------------------------------------

def test_mirror_reflects_player_across_axis():
    player = solid(1, Position(1, 1))
    enemy = Entity(2, Position(2, 1), {Solid: Solid(), Mirror: Mirror(Axis.HORIZONTAL)})
    g = sandbox([player, enemy], [MirrorMechanic()], width=3, height=3)

    g.step(Action.MOVE_NORTH)  # player north; horizontal mirror -> enemy south
    assert player.position == Position(1, 0)
    assert enemy.position == Position(2, 2)


def test_mirror_same_direction_follows_player():
    player = solid(1, Position(1, 1))
    enemy = Entity(2, Position(2, 2), {Solid: Solid(), Mirror: Mirror(Axis.HORIZONTAL, same_direction=True)})
    g = sandbox([player, enemy], [MirrorMechanic()], width=3, height=3)

    g.step(Action.MOVE_NORTH)
    assert enemy.position == Position(2, 1)


def test_mirror_does_not_move_when_player_stays():
    player = solid(1, Position(1, 1))
    enemy = Entity(2, Position(2, 1), {Solid: Solid(), Mirror: Mirror(Axis.HORIZONTAL)})
    g = sandbox([player, enemy], [MirrorMechanic()], width=3, height=3)

    g.step(Action.WAIT)
    assert enemy.position == Position(2, 1)


# --- Switches -------------------------------------------------------------

def wall(eid, pos):
    return Entity(eid, pos, {Solid: Solid()})


def disable_solid_target(target_id):
    return SwitchTarget(target_id, Solid, "enabled", value_when_active=False, value_when_inactive=True)


def test_weight_plate_opens_and_recloses_wall():
    player = solid(1, Position(0, 0))
    plate = Entity(2, Position(1, 0), {Switch: Switch("weight", targets=(disable_solid_target(3),))})
    barrier = wall(3, Position(4, 0))
    g = sandbox([player, plate, barrier], [SwitchMechanic()], width=5, height=1)

    g.step(Action.MOVE_EAST)  # onto plate
    assert not barrier.get(Solid).enabled  # wall opened while occupied
    g.step(Action.MOVE_EAST)  # off plate
    assert barrier.get(Solid).enabled  # wall recloses


def test_step_set_switch_latches_and_opens_door():
    from gridlab.mechanics.keydoor import Door

    player = solid(1, Position(0, 0))
    door = Entity(3, Position(4, 0), {Solid: Solid(), Door: Door(key_type=None)})
    targets = (
        SwitchTarget(3, Door, "open", True, False),
        SwitchTarget(3, Solid, "enabled", False, True),
    )
    switch = Entity(2, Position(1, 0), {Switch: Switch("step", targets=targets, behavior="set")})
    g = sandbox([player, switch, door], [SwitchMechanic()], width=5, height=1)

    g.step(Action.MOVE_EAST)  # step on switch
    assert door.get(Door).open and not door.get(Solid).enabled
    g.step(Action.MOVE_EAST)  # leave switch; "set" latches, door stays open
    assert door.get(Door).open


def test_interact_switch_toggles_target():
    player = solid(1, Position(1, 0))
    switch = Entity(2, Position(1, 0), {Switch: Switch("interact", targets=(disable_solid_target(3),), behavior="toggle")})
    barrier = wall(3, Position(3, 0))
    g = sandbox([player, switch, barrier], [SwitchMechanic()], width=4, height=1)

    g.step(Action.INTERACT)
    assert not barrier.get(Solid).enabled
    g.step(Action.INTERACT)
    assert barrier.get(Solid).enabled


def test_all_active_group_fires_when_all_members_active():
    player = solid(1, Position(0, 0))
    plate_a = Entity(2, Position(1, 0), {Switch: Switch("weight")})
    block = Entity(3, Position(0, 1), {Solid: Solid()})  # sits on plate_b
    plate_b = Entity(4, Position(0, 1), {Switch: Switch("weight")})
    barrier = wall(6, Position(2, 1))
    group = Entity(5, None, {AllActiveGroup: AllActiveGroup(members=(2, 4), targets=(disable_solid_target(6),))})
    g = sandbox(
        [player, plate_a, block, plate_b, barrier, group],
        [SwitchMechanic(), SwitchGroupMechanic()],
        width=3,
        height=2,
    )

    g.step(Action.MOVE_EAST)  # player steps on plate_a; block already on plate_b
    assert not barrier.get(Solid).enabled  # both plates active -> group opens wall


def test_ordered_group_completes_in_sequence():
    player = solid(1, Position(0, 0))
    s_a = Entity(2, Position(1, 0), {Switch: Switch("step", behavior="set")})
    s_b = Entity(3, Position(2, 0), {Switch: Switch("step", behavior="set")})
    barrier = wall(5, Position(3, 1))
    group = Entity(4, None, {OrderedSwitchGroup: OrderedSwitchGroup(sequence=(2, 3), targets=(disable_solid_target(5),))})
    g = sandbox(
        [player, s_a, s_b, barrier, group],
        [SwitchMechanic(), SwitchGroupMechanic()],
        width=4,
        height=2,
    )

    g.step(Action.MOVE_EAST)  # s_a (correct first)
    assert barrier.get(Solid).enabled  # not complete yet
    g.step(Action.MOVE_EAST)  # s_b (correct second) -> complete
    assert not barrier.get(Solid).enabled


def test_ordered_group_resets_on_wrong_order():
    player = solid(1, Position(0, 0))
    s_b = Entity(2, Position(1, 0), {Switch: Switch("step", behavior="set")})  # wrong first
    s_a = Entity(3, Position(2, 0), {Switch: Switch("step", behavior="set")})
    barrier = wall(5, Position(3, 1))
    # sequence expects s_a (id 3) then s_b (id 2)
    group = Entity(4, None, {OrderedSwitchGroup: OrderedSwitchGroup(sequence=(3, 2), targets=(disable_solid_target(5),))})
    g = sandbox(
        [player, s_b, s_a, barrier, group],
        [SwitchMechanic(), SwitchGroupMechanic()],
        width=4,
        height=2,
    )

    g.step(Action.MOVE_EAST)  # steps on s_b first (out of order) -> reset
    g.step(Action.MOVE_EAST)  # steps on s_a -> only advances to 1, not complete
    assert barrier.get(Solid).enabled  # never completed
    assert group.get(OrderedSwitchGroup).next_index == 1
