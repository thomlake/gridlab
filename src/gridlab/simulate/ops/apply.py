"""The single change applier.

`apply_change` is the one applier shared by commit (against authoritative state)
and projection (against a copy). Keeping a single applier guarantees that "what
the resolver saw" and "what commit did" can never diverge. It lives in `ops`
because it interprets `Change` vocabulary; the `model` layer knows nothing of it.
"""

from gridlab.simulate.model.components import Health
from gridlab.simulate.model.state import State
from gridlab.simulate.ops.change import (
    AddComponent,
    Change,
    CreateEntity,
    Damage,
    DestroyEntity,
    Relocate,
    RemoveComponent,
    SetComponent,
)


def apply_change(state: State, change: Change) -> None:
    """Apply one canonical change to a state in place.

    Assumes the change is well formed (the validator has, or will, check the
    whole transaction); it fails loudly rather than papering over bad input.
    """

    if isinstance(change, Relocate):
        state.relocate(change.entity, change.source, change.destination)

    elif isinstance(change, SetComponent):
        state.set_component(change.entity, change.component)

    elif isinstance(change, AddComponent):
        state.add_component(change.entity, change.component)

    elif isinstance(change, RemoveComponent):
        state.remove_component(change.entity, change.component_type)

    elif isinstance(change, CreateEntity):
        state.add_entity(change.entity.copy())

    elif isinstance(change, DestroyEntity):
        state.destroy_entity(change.entity)

    elif isinstance(change, Damage):
        health = state.get_component(change.entity, Health)

        if health is None:
            raise ValueError(
                f"cannot damage entity without Health: {change.entity.value}"
            )

        reduced = max(0, health.current - change.amount)
        state.set_component(
            change.entity, Health(current=reduced, maximum=health.maximum)
        )

    else:
        raise TypeError(f"unknown change type: {type(change).__name__}")
