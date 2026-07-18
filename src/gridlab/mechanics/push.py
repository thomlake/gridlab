"""Pushable blocks.

Expansion adds the block's movement to the actor's proposal so the resolver
handles the two movements atomically. The kernel contains no push-specific
logic: the block vacates its tile within the same proposal, which is exactly
what the intra-proposal occupancy rule already permits.
"""

from dataclasses import dataclass

from gridlab.mechanic import Mechanic
from gridlab.proposals import Movement
from gridlab.types import Move


@dataclass
class Pushable:
    push_class: str = "normal"


@dataclass
class CanPush:
    allowed_classes: frozenset[str]


class PushMechanic(Mechanic):
    def expand(self, *, view, context, request, proposal) -> None:
        if not isinstance(request.action, Move):
            return

        actor = view.entity(request.actor_id)
        can_push = actor.maybe(CanPush)
        if can_push is None or actor.position is None:
            return

        direction = request.action.direction
        block_source = actor.position.step(direction)
        occupant_id = view.solid_at(block_source)
        if occupant_id is None:
            return

        occupant = view.entity(occupant_id)
        pushable = occupant.maybe(Pushable)
        if pushable is None or pushable.push_class not in can_push.allowed_classes:
            return

        # Add the block's movement one tile further along. Its destination's
        # validity (bounds/terrain/occupancy) is checked by the resolver, and if
        # it fails the whole atomic proposal fails, so the actor won't move
        # either.
        block_destination = block_source.step(direction)
        proposal.movements.append(
            Movement(occupant_id, block_source, block_destination)
        )
