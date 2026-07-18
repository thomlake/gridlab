"""Proposal expansion: shared path, default movement, mechanic augmentation."""

from gridlab.expand import expand_request
from gridlab.proposals import ActionRequest, Movement
from gridlab.types import Interact, Move, Direction, Position, Wait
from gridlab.world import WorldView

from tests.support import solid, world


class AppendMoveMechanic:
    """Stand-in for a push-style mechanic: appends a second movement."""

    def __init__(self, entity_id, source, destination):
        self._movement = Movement(entity_id, source, destination)

    def expand(self, *, view, context, request, proposal):
        proposal.movements.append(self._movement)


def test_move_produces_default_one_tile_movement():
    p = solid(1, Position(1, 1))
    w = world(3, 3, [p])
    req = ActionRequest(actor_id=1, action=Move(Direction.EAST))
    proposal = expand_request(WorldView(w), req, mechanics=[], context=None, proposal_id=0)
    assert proposal.movements == [Movement(1, Position(1, 1), Position(2, 1))]


def test_interact_and_wait_have_no_default_movement():
    p = solid(1, Position(1, 1))
    w = world(3, 3, [p])
    for action in (Interact(), Wait()):
        req = ActionRequest(actor_id=1, action=action)
        proposal = expand_request(WorldView(w), req, mechanics=[], context=None, proposal_id=0)
        assert proposal.movements == []


def test_mechanic_augments_proposal_in_order():
    p = solid(1, Position(1, 1))
    block = solid(2, Position(2, 1))
    w = world(4, 3, [p, block])
    req = ActionRequest(actor_id=1, action=Move(Direction.EAST))
    mech = AppendMoveMechanic(2, Position(2, 1), Position(3, 1))
    proposal = expand_request(WorldView(w), req, mechanics=[mech], context=None, proposal_id=0)
    # default player move + appended block move
    assert proposal.movements == [
        Movement(1, Position(1, 1), Position(2, 1)),
        Movement(2, Position(2, 1), Position(3, 1)),
    ]
