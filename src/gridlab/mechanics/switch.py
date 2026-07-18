"""Switches, switch targets, and switch groups.

A switch's *activation* changes its own ``active`` state; that change then drives
reactive *target* operations (open a door, disable a wall, toggle a trap). Both
individual switches and groups converge on the same rule: when an ``active``
field transitions this wave, apply the associated targets.

Ordering: list ``SwitchMechanic`` before ``SwitchGroupMechanic`` so groups read
already-updated member states within the same wave.
"""

from dataclasses import dataclass, field

from gridlab.entity import Entity
from gridlab.mechanic import Mechanic
from gridlab.types import EntityId, Interact


@dataclass(frozen=True)
class SwitchTarget:
    """Set ``target_id``'s ``component.field`` depending on the driver's active
    state. Opening a door is two targets (Door.open and Solid.enabled); a wall
    or trap is a single Solid/Hazard target."""

    target_id: EntityId
    component: type
    field: str
    value_when_active: object
    value_when_inactive: object


@dataclass
class Switch:
    activation: str  # "step" | "weight" | "interact"
    targets: tuple[SwitchTarget, ...] = ()
    active: bool = False
    behavior: str = "set"  # "set" | "toggle"


@dataclass
class AllActiveGroup:
    members: tuple[EntityId, ...]
    targets: tuple[SwitchTarget, ...] = ()
    satisfied: bool = False


@dataclass
class OrderedSwitchGroup:
    sequence: tuple[EntityId, ...]
    targets: tuple[SwitchTarget, ...] = ()
    next_index: int = 0
    reset_on_error: bool = True
    completed: bool = False


def apply_targets(world, changes, targets, active: bool) -> None:
    """Set each target's field to its active/inactive value, recording changes."""
    for target in targets:
        entity = world.entities.get(target.target_id)
        if entity is None:
            continue

        value = target.value_when_active if active else target.value_when_inactive
        current = getattr(entity.get(target.component), target.field)
        if current != value:
            changes.set_component_field(entity, target.component, target.field, value)


def _switch_active_changes(changes) -> set[EntityId]:
    return {
        c.entity_id
        for c in changes.component_changes
        if c.component == "Switch" and c.field == "active"
    }


def _occupied_by_other_solid(world, pos, switch_id: EntityId) -> bool:
    occupant = world.solid_at.get(pos)
    return occupant is not None and occupant != switch_id


class SetSwitchActiveEffect:
    """Proposal-bound activation for interact switches (fires once, atomically
    with the interact)."""

    def __init__(self, switch_id: EntityId, active: bool) -> None:
        self.switch_id = switch_id
        self.active = active

    def validate(self, view) -> bool:
        return view.maybe_entity(self.switch_id) is not None

    def apply(self, world, changes) -> None:
        switch = world.entities[self.switch_id]
        changes.set_component_field(switch, Switch, "active", self.active)


class SwitchMechanic(Mechanic):
    def expand(self, *, view, context, request, proposal) -> None:
        if not isinstance(request.action, Interact):
            return

        actor = view.entity(request.actor_id)
        if actor.position is None:
            return

        for eid in sorted(view.entities_at(actor.position)):
            switch = view.entity(eid).maybe(Switch)
            if switch is None or switch.activation != "interact":
                continue

            # Interact toggles.
            proposal.effects.append(SetSwitchActiveEffect(eid, not switch.active))

    def react(self, *, world, context, outcomes, changes, requests) -> None:
        entered_tiles = {movement.destination for movement in changes.movements}

        # 1. Recompute step/weight switch state (interact is handled in expand).
        for eid in sorted(world.entities):
            entity = world.entities[eid]
            switch = entity.maybe(Switch)
            if switch is None or entity.position is None:
                continue

            if switch.activation == "weight":
                occupied = _occupied_by_other_solid(world, entity.position, eid)
                if occupied != switch.active:
                    changes.set_component_field(entity, Switch, "active", occupied)

            elif switch.activation == "step" and entity.position in entered_tiles:
                if switch.behavior == "toggle":
                    changes.set_component_field(entity, Switch, "active", not switch.active)
                elif not switch.active:  # "set": latch on first entry
                    changes.set_component_field(entity, Switch, "active", True)

        # 2. Apply targets for switches whose active transitioned this wave.
        for sid in sorted(_switch_active_changes(changes)):
            switch = world.entities[sid].get(Switch)
            apply_targets(world, changes, switch.targets, switch.active)


class SwitchGroupMechanic(Mechanic):
    def react(self, *, world, context, outcomes, changes, requests) -> None:
        became_active = {
            sid
            for sid in _switch_active_changes(changes)
            if world.entities[sid].get(Switch).active
        }

        for eid in sorted(world.entities):
            entity = world.entities[eid]
            self._react_all_active(world, entity, changes)
            self._react_ordered(world, entity, changes, became_active)

    def _react_all_active(self, world, entity: Entity, changes) -> None:
        group = entity.maybe(AllActiveGroup)
        if group is None:
            return

        satisfied = all(
            world.entities[m].get(Switch).active for m in group.members
        )
        if satisfied != group.satisfied:
            changes.set_component_field(entity, AllActiveGroup, "satisfied", satisfied)
            apply_targets(world, changes, group.targets, satisfied)

    def _react_ordered(
        self, world, entity: Entity, changes, became_active: set[EntityId]
    ) -> None:
        group = entity.maybe(OrderedSwitchGroup)
        if group is None or group.completed:
            return

        # Process switches that turned on this wave in id order (ordered puzzles
        # are normally one activation per wave).
        for sid in sorted(became_active):
            if sid not in group.sequence:
                continue

            if sid == group.sequence[group.next_index]:
                group.next_index += 1
                changes.set_component_field(
                    entity, OrderedSwitchGroup, "next_index", group.next_index
                )
                if group.next_index == len(group.sequence):
                    changes.set_component_field(
                        entity, OrderedSwitchGroup, "completed", True
                    )
                    apply_targets(world, changes, group.targets, True)
            elif group.reset_on_error:
                group.next_index = 0
                changes.set_component_field(
                    entity, OrderedSwitchGroup, "next_index", 0
                )
