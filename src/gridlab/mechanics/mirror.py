"""Mirror enemy.

Observes the player's committed displacement and queues a movement for a later
world wave. Because that request goes through the same expansion path as any
other, a mirror enemy can push blocks, open doors, and so on.
"""

from dataclasses import dataclass

from gridlab.mechanic import Mechanic
from gridlab.proposals import ActionRequest
from gridlab.types import Axis, Direction, Move

# Reverse of Direction.delta, for reading a displacement back into a direction.
_DELTA_TO_DIRECTION = {direction.delta: direction for direction in Direction}


@dataclass
class Mirror:
    axis: Axis
    same_direction: bool = False


class MirrorMechanic(Mechanic):
    def react(self, *, world, context, outcomes, changes, requests) -> None:
        # Find the player's committed displacement this wave (if any).
        player_direction = None
        for movement in changes.movements:
            if movement.entity_id != world.player_id:
                continue

            delta = (
                movement.destination.x - movement.source.x,
                movement.destination.y - movement.source.y,
            )
            player_direction = _DELTA_TO_DIRECTION.get(delta)

        if player_direction is None:
            return  # the player didn't move a single cardinal step

        for eid in sorted(world.entities):
            entity = world.entities[eid]
            mirror = entity.maybe(Mirror)
            if mirror is None:
                continue

            direction = (
                player_direction
                if mirror.same_direction
                else player_direction.mirrored(mirror.axis)
            )
            requests.append(ActionRequest(entity.id, Move(direction), origin="mirror"))
