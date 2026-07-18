"""Patrol enemies.

A patrol queues an autonomous move once per turn (subject to its schedule). If
that move fails, it reverses direction and queues a single fallback move in the
new direction. "Single" is enforced two ways: per-turn tracking (a patrol
reverses at most once per turn) and the engine's bounded world waves.
"""

from dataclasses import dataclass

from gridlab.mechanic import Mechanic
from gridlab.proposals import ActionRequest
from gridlab.types import Direction, EntityId, Move


@dataclass
class Patrol:
    direction: Direction
    reverse_on_failure: bool = True
    retry_after_reverse: bool = True


@dataclass
class Schedule:
    period: int = 1
    phase: int = 0


class PatrolMechanic(Mechanic):
    def __init__(self) -> None:
        self._context: object | None = None
        self._reversed_this_turn: set[EntityId] = set()

    def _reset_if_new_turn(self, context: object) -> None:
        if context is not self._context:
            self._context = context
            self._reversed_this_turn = set()

    def begin_world_update(self, *, view, context, requests) -> None:
        self._reset_if_new_turn(context)

        for entity in view.entities():
            patrol = entity.maybe(Patrol)
            if patrol is None:
                continue

            schedule = entity.maybe(Schedule)
            if schedule is not None and view.turn % schedule.period != schedule.phase:
                continue

            requests.append(
                ActionRequest(entity.id, Move(patrol.direction), origin="patrol")
            )

    def react(self, *, world, context, outcomes, changes, requests) -> None:
        self._reset_if_new_turn(context)

        for outcome in outcomes:
            if outcome.succeeded:
                continue

            entity = world.entities.get(outcome.owner_id)
            if entity is None:
                continue

            patrol = entity.maybe(Patrol)
            # Only react to a patrol's own failed move, and reverse at most once
            # per turn so a failed fallback doesn't reverse it straight back.
            if patrol is None or not patrol.reverse_on_failure:
                continue
            if entity.id in self._reversed_this_turn:
                continue

            new_direction = patrol.direction.opposite
            changes.set_component_field(entity, Patrol, "direction", new_direction)
            self._reversed_this_turn.add(entity.id)

            if patrol.retry_after_reverse:
                requests.append(
                    ActionRequest(
                        entity.id,
                        Move(new_direction),
                        origin="patrol-fallback",
                        attempt=1,
                    )
                )
