"""Hazards (spikes).

Hazards are non-solid, so entities move onto them freely. Damage is applied
reactively: on *entering* a hazard (an immediate hit), and at end-of-turn for
*remaining* on one. To avoid double-hitting on the turn an entity steps on, the
end-of-turn tick skips entities that entered this same turn — tracked per turn
via the unique TurnContext identity.
"""

from dataclasses import dataclass

from gridlab.entity import Entity, Health
from gridlab.mechanic import Mechanic
from gridlab.types import EntityId, Position
from gridlab.world import WorldState


@dataclass
class Hazard:
    damage: int
    enabled: bool = True


class HazardMechanic(Mechanic):
    def __init__(self) -> None:
        # Per-turn state, reset when a new TurnContext is seen. Deterministic:
        # both context identity and entrant membership derive from the run.
        self._context: object | None = None
        self._entrants_this_turn: set[EntityId] = set()

    def _reset_if_new_turn(self, context: object) -> None:
        if context is not self._context:
            self._context = context
            self._entrants_this_turn = set()

    def _hazard_damage_at(self, world: WorldState, pos: Position) -> int:
        total = 0
        for eid in world.entities_at.get(pos, ()):
            hazard = world.entities[eid].maybe(Hazard)
            if hazard is not None and hazard.enabled:
                total += hazard.damage

        return total

    def _apply_damage(self, entity: Entity, amount: int, changes) -> None:
        health = entity.maybe(Health)
        if health is None or amount <= 0:
            return

        changes.set_component_field(entity, Health, "current", health.current - amount)

    def react(self, *, world, context, outcomes, changes, requests) -> None:
        self._reset_if_new_turn(context)

        # Committed movements only: a blocked move never steps onto a hazard.
        for movement in changes.movements:
            entity = world.entities.get(movement.entity_id)
            if entity is None:
                continue

            damage = self._hazard_damage_at(world, movement.destination)
            if damage > 0:
                self._entrants_this_turn.add(entity.id)
                self._apply_damage(entity, damage, changes)

    def end_turn(self, *, world, context, changes) -> None:
        self._reset_if_new_turn(context)

        # id-ordered for deterministic damage-record ordering.
        for eid in sorted(world.entities):
            if eid in self._entrants_this_turn:
                continue  # already hit on the way in this turn

            entity = world.entities[eid]
            if entity.position is None:
                continue

            damage = self._hazard_damage_at(world, entity.position)
            if damage > 0:
                self._apply_damage(entity, damage, changes)
