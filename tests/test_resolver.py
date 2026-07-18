"""Kernel occupancy and conflict semantics (design doc §11, §23.2)."""

from dataclasses import dataclass

from gridlab.entity import Solid
from gridlab.resolver import resolve
from gridlab.types import FailureReason, Position
from gridlab.world import WorldView

from tests.support import move, nonsolid, proposal, solid, world


@dataclass
class StubEffect:
    ok: bool
    applied: bool = False

    def validate(self, view) -> bool:
        return self.ok

    def apply(self, world, changes) -> None:
        self.applied = True


def only(outcomes):
    assert len(outcomes) == 1
    return outcomes[0]


def test_ordinary_move_into_empty_floor_succeeds():
    p = solid(1, Position(1, 1))
    w = world(3, 3, [p])
    out = only(resolve(WorldView(w), [proposal(0, p, [move(p, Position(2, 1))])]))
    assert out.succeeded and out.failure_reason is None


def test_solid_mover_blocked_by_terrain():
    p = solid(1, Position(1, 1))
    w = world(3, 3, [p], walls=[Position(2, 1)])
    out = only(resolve(WorldView(w), [proposal(0, p, [move(p, Position(2, 1))])]))
    assert not out.succeeded
    assert out.failure_reason is FailureReason.BLOCKED_BY_TERRAIN


def test_nonsolid_mover_passes_terrain():
    # Symmetric rule: terrain blocks only solids.
    ghost = nonsolid(1, Position(1, 1))
    w = world(3, 3, [ghost], walls=[Position(2, 1)])
    out = only(resolve(WorldView(w), [proposal(0, ghost, [move(ghost, Position(2, 1))])]))
    assert out.succeeded


def test_solid_mover_blocked_by_enabled_solid_entity():
    p = solid(1, Position(1, 1))
    wall_entity = solid(2, Position(2, 1))
    w = world(3, 3, [p, wall_entity])
    out = only(resolve(WorldView(w), [proposal(0, p, [move(p, Position(2, 1))])]))
    assert not out.succeeded
    assert out.failure_reason is FailureReason.BLOCKED_BY_ENTITY


def test_disabled_solid_does_not_block():
    p = solid(1, Position(1, 1))
    door = solid(2, Position(2, 1))
    door.get(Solid).enabled = False
    w = world(3, 3, [p, door])
    out = only(resolve(WorldView(w), [proposal(0, p, [move(p, Position(2, 1))])]))
    assert out.succeeded


def test_nonsolid_mover_passes_solid_entity_freely():
    ghost = nonsolid(1, Position(1, 1))
    wall_entity = solid(2, Position(2, 1))
    w = world(3, 3, [ghost, wall_entity], player_id=1)
    out = only(resolve(WorldView(w), [proposal(0, ghost, [move(ghost, Position(2, 1))])]))
    assert out.succeeded  # no override needed for a non-solid mover


def test_occupancy_override_lets_solid_mover_enter_solid_tile():
    p = solid(1, Position(1, 1))
    door = solid(2, Position(2, 1))
    w = world(3, 3, [p, door])
    prop = proposal(0, p, [move(p, Position(2, 1))], overrides=[door.id])
    out = only(resolve(WorldView(w), [prop]))
    assert out.succeeded


def test_push_intra_proposal_vacate_succeeds():
    p = solid(1, Position(1, 1))
    block = solid(2, Position(2, 1))
    w = world(3, 3, [p, block])
    # Block vacates (2,1) -> (3,1) is out of a 3-wide map, so use a 4-wide map.
    w = world(4, 3, [p, block])
    prop = proposal(
        0,
        p,
        [move(block, Position(3, 1)), move(p, Position(2, 1))],
    )
    out = only(resolve(WorldView(w), [prop]))
    assert out.succeeded


def test_same_destination_conflict_priority_wins():
    a = solid(1, Position(0, 1))
    b = solid(2, Position(2, 1))
    w = world(3, 3, [a, b])
    pa = proposal(0, a, [move(a, Position(1, 1))], priority=1)
    pb = proposal(1, b, [move(b, Position(1, 1))], priority=0)
    outs = {o.proposal_id: o for o in resolve(WorldView(w), [pa, pb])}
    assert outs[0].succeeded
    assert not outs[1].succeeded
    assert outs[1].failure_reason is FailureReason.DESTINATION_CONFLICT


def test_same_destination_tie_broken_by_owner_id():
    a = solid(1, Position(0, 1))
    b = solid(2, Position(2, 1))
    w = world(3, 3, [a, b])
    pa = proposal(0, a, [move(a, Position(1, 1))])
    pb = proposal(1, b, [move(b, Position(1, 1))])
    outs = {o.proposal_id: o for o in resolve(WorldView(w), [pa, pb])}
    assert outs[0].succeeded  # owner 1 < owner 2
    assert not outs[1].succeeded


def test_swap_conflict_rejects_both():
    a = solid(1, Position(1, 1))
    b = solid(2, Position(2, 1))
    w = world(4, 3, [a, b])
    pa = proposal(0, a, [move(a, Position(2, 1))])
    pb = proposal(1, b, [move(b, Position(1, 1))])
    outs = resolve(WorldView(w), [pa, pb])
    assert all(not o.succeeded for o in outs)
    assert all(o.failure_reason is FailureReason.SWAP_CONFLICT for o in outs)


def test_out_of_bounds_blocked():
    p = solid(1, Position(0, 1))
    w = world(3, 3, [p])
    out = only(resolve(WorldView(w), [proposal(0, p, [move(p, Position(-1, 1))])]))
    assert not out.succeeded
    assert out.failure_reason is FailureReason.BLOCKED_BY_TERRAIN


def test_snapshot_mismatch_is_invalid():
    from gridlab.proposals import Movement

    p = solid(1, Position(1, 1))
    w = world(3, 3, [p])
    # source claims (0,1) but entity is at (1,1)
    stale = proposal(0, p, [Movement(1, Position(0, 1), Position(0, 0))])
    out = only(resolve(WorldView(w), [stale]))
    assert not out.succeeded
    assert out.failure_reason is FailureReason.INVALID_PROPOSAL


def test_effect_validation_gates_proposal():
    p = solid(1, Position(1, 1))
    w = world(3, 3, [p])
    bad = proposal(0, p, [move(p, Position(2, 1))], effects=[StubEffect(ok=False)])
    out = only(resolve(WorldView(w), [bad]))
    assert not out.succeeded
    assert out.failure_reason is FailureReason.INVALID_EFFECT

    good = proposal(0, p, [move(p, Position(2, 1))], effects=[StubEffect(ok=True)])
    assert only(resolve(WorldView(w), [good])).succeeded


def test_internal_group_inconsistency_two_movers_same_tile():
    a = solid(1, Position(0, 1))
    b = solid(2, Position(2, 1))
    w = world(3, 3, [a, b])
    prop = proposal(0, a, [move(a, Position(1, 1)), move(b, Position(1, 1))])
    out = only(resolve(WorldView(w), [prop]))
    assert not out.succeeded
    assert out.failure_reason is FailureReason.INVALID_PROPOSAL


def test_no_cross_proposal_vacation_no_train_following():
    # A wants B's tile; B moves away in a separate proposal. Per §11.5, each
    # proposal is validated against the snapshot, so A is still blocked.
    a = solid(1, Position(0, 1))
    b = solid(2, Position(1, 1))
    w = world(3, 3, [a, b])
    pa = proposal(0, a, [move(a, Position(1, 1))])
    pb = proposal(1, b, [move(b, Position(2, 1))])
    outs = {o.proposal_id: o for o in resolve(WorldView(w), [pa, pb])}
    assert outs[1].succeeded  # B moves freely
    assert not outs[0].succeeded  # A blocked by B's snapshot position
    assert outs[0].failure_reason is FailureReason.BLOCKED_BY_ENTITY
