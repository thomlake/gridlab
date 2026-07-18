"""Keys and doors.

Two homes for non-spatial effects, as the design intends:

* Key collection is *reactive* — it happens because an eligible entity's
  committed movement landed on a key tile.
* Door traversal is *proposal-bound* — the unlock and the step-through are one
  atomic operation. Expansion declares an occupancy override (so the resolver
  lets the solid actor onto the still-solid door tile) paired with effects that
  open the door, disable its solid, and consume the key. The override is only
  valid because of that paired disable effect (§7.3).
"""

from dataclasses import dataclass, field

from gridlab.mechanic import Mechanic
from gridlab.entity import Solid
from gridlab.types import EntityId, Move


@dataclass
class Key:
    key_type: str


@dataclass
class Keyring:
    counts: dict[str, int] = field(default_factory=dict)


@dataclass
class Door:
    # key_type None means the door opens on traversal without a key.
    key_type: str | None
    open: bool = False
    consume_key: bool = True


class OpenDoorEffect:
    """Open a door and stop it contending for its tile."""

    def __init__(self, door_id: EntityId) -> None:
        self.door_id = door_id

    def validate(self, view) -> bool:
        door = view.entity(self.door_id).maybe(Door)
        return door is not None and not door.open

    def apply(self, world, changes) -> None:
        door_entity = world.entities[self.door_id]
        changes.set_component_field(door_entity, Door, "open", True)
        if door_entity.has(Solid):
            changes.disable_solid(door_entity)


class ConsumeKeyEffect:
    def __init__(self, actor_id: EntityId, key_type: str) -> None:
        self.actor_id = actor_id
        self.key_type = key_type

    def validate(self, view) -> bool:
        keyring = view.entity(self.actor_id).maybe(Keyring)
        return keyring is not None and keyring.counts.get(self.key_type, 0) > 0

    def apply(self, world, changes) -> None:
        actor = world.entities[self.actor_id]
        keyring = actor.get(Keyring)
        new_counts = dict(keyring.counts)
        new_counts[self.key_type] -= 1
        changes.set_component_field(actor, Keyring, "counts", new_counts)


class KeyDoorMechanic(Mechanic):
    def expand(self, *, view, context, request, proposal) -> None:
        if not isinstance(request.action, Move):
            return

        actor = view.entity(request.actor_id)
        if actor.position is None:
            return

        target = actor.position.step(request.action.direction)
        door_id = view.solid_at(target)
        if door_id is None:
            return

        door = view.entity(door_id).maybe(Door)
        if door is None or door.open:
            return

        if door.key_type is not None:
            keyring = actor.maybe(Keyring)
            if keyring is None or keyring.counts.get(door.key_type, 0) <= 0:
                # No compatible key: leave the proposal alone so the resolver
                # blocks the move on the closed door.
                return

        proposal.occupancy_overrides.add(door_id)
        proposal.effects.append(OpenDoorEffect(door_id))
        if door.key_type is not None and door.consume_key:
            proposal.effects.append(ConsumeKeyEffect(actor.id, door.key_type))

    def react(self, *, world, context, outcomes, changes, requests) -> None:
        # Collect any key an entity with a keyring just stepped onto.
        for movement in changes.movements:
            entity = world.entities.get(movement.entity_id)
            if entity is None or not entity.has(Keyring):
                continue

            for other_id in sorted(world.entities_at.get(movement.destination, ())):
                key = world.entities[other_id].maybe(Key)
                if key is None:
                    continue

                current = entity.get(Keyring).counts
                new_counts = dict(current)
                new_counts[key.key_type] = new_counts.get(key.key_type, 0) + 1
                changes.set_component_field(entity, Keyring, "counts", new_counts)
                changes.remove(other_id)
