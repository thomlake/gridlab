"""The authoritative resolvers for each request type.

Movement mechanics (collision, recursive pushing, door entry) live inside the
`Move` resolver rather than as separate committed changes; all spatial intents
(`Move`, `Teleport`, `Swap`) emit the same canonical `Relocate` so downstream
mechanics compose across them (design Part V).

Directly requestable changes get thin resolvers that perform light reference
checks and then add the change (design Section 18).
"""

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
from gridlab.simulate.model.components import (
    CanPush,
    Door,
    Health,
    Inventory,
    Key,
    Pushable,
    Solid,
)
from gridlab.simulate.model.geometry import Position, are_adjacent
from gridlab.simulate.model.ids import EntityId
from gridlab.simulate.ops.request import (
    Attack,
    Drop,
    Move,
    Open,
    Pickup,
    Request,
    Swap,
    Teleport,
    Wait,
)
from gridlab.simulate.ops.resolution import ResolutionContext, ResolverRegistry
from gridlab.simulate.model.state import StateView, solid_at

# Default damage dealt by a bare `Attack` with no weapon component.
DEFAULT_ATTACK_DAMAGE = 1


def _has_matching_key(state: StateView, opener: EntityId, key_id: str) -> bool:
    """True if `opener` carries a Key whose id matches `key_id`."""

    inventory = state.get_component(opener, Inventory)

    if inventory is None:
        return False

    for item in inventory.items:
        key = state.get_component(item, Key)

        if key is not None and key.key_id == key_id:
            return True

    return False


# --- Movement -----------------------------------------------------------------


def resolve_move(context: ResolutionContext, request: Move) -> None:
    state = context.state

    if not state.exists(request.entity):
        context.reject("entity_missing", request=request)

    source = state.position_of(request.entity)

    if source is None:
        context.reject("entity_not_positioned", request=request)

    if not are_adjacent(source, request.destination):
        context.reject("non_adjacent_move", request=request)

    occupant = solid_at(state, request.destination)

    if occupant is not None:
        _resolve_move_occupant(
            context,
            mover=request.entity,
            occupant=occupant,
            source=source,
            destination=request.destination,
        )

    # Re-query: a push or door-open may have cleared the tile.
    blocker = solid_at(context.state, request.destination)

    if blocker is not None:
        context.reject("blocked", request=request, blocker=blocker)

    context.add(
        Relocate(
            entity=request.entity,
            source=source,
            destination=request.destination,
        )
    )


def _resolve_move_occupant(
    context: ResolutionContext,
    *,
    mover: EntityId,
    occupant: EntityId,
    source: Position,
    destination: Position,
) -> None:
    """Handle a solid occupant in the mover's path: door entry, then pushing."""

    state = context.state

    # Door entry: a closed door yields to a mover carrying its key.
    door = state.get_component(occupant, Door)

    if door is not None and not door.open:
        if _has_matching_key(state, mover, door.key_id):
            context.resolve(Open(opener=mover, door=occupant))

            return

        context.reject("blocked", blocker=occupant)

    # Pushing: the mover must be able to push and the occupant must be pushable.
    # CanPush and Pushable are orthogonal: a chain-pushing crate carries both
    # (it can be shoved *and* shoves the next crate), while a Pushable-only
    # entity is a heavy anchor that stops a chain when shoved into an occupant.
    if not state.has_component(mover, CanPush):
        context.reject("blocked", blocker=occupant)

    if not state.has_component(occupant, Pushable):
        context.reject("blocked", blocker=occupant)

    offset = destination - source
    context.resolve(Move(entity=occupant, destination=destination + offset))


def resolve_teleport(context: ResolutionContext, request: Teleport) -> None:
    state = context.state
    source = state.position_of(request.entity)

    if source is None:
        context.reject("entity_not_positioned", request=request)

    occupant = solid_at(state, request.destination)

    if occupant is not None and occupant != request.entity:
        context.reject("invalid_teleport_destination", request=request)

    context.add(
        Relocate(
            entity=request.entity,
            source=source,
            destination=request.destination,
        )
    )


def resolve_swap(context: ResolutionContext, request: Swap) -> None:
    state = context.state
    first_position = state.position_of(request.first)
    second_position = state.position_of(request.second)

    if first_position is None or second_position is None:
        context.reject("entity_not_positioned", request=request)

    if request.first == request.second:
        context.reject("swap_self", request=request)

    # Two coupled relocations; the validator tolerates the transient state where
    # both tiles are momentarily double-occupied and checks only the final one.
    context.add(
        Relocate(
            entity=request.first,
            source=first_position,
            destination=second_position,
        )
    )
    context.add(
        Relocate(
            entity=request.second,
            source=second_position,
            destination=first_position,
        )
    )


def resolve_wait(context: ResolutionContext, request: Wait) -> None:
    # Waiting commits an empty transaction; this keeps every activation uniform.
    return None


# --- Locks --------------------------------------------------------------------


def resolve_open(context: ResolutionContext, request: Open) -> None:
    state = context.state
    door = state.get_component(request.door, Door)

    if door is None:
        context.reject("invalid_target", request=request)

    if door.open:
        context.reject("already_open", request=request)

    if not _has_matching_key(state, request.opener, door.key_id):
        context.reject("missing_key", request=request)

    context.add(
        SetComponent(
            entity=request.door,
            component=Door(key_id=door.key_id, open=True),
        )
    )

    # An open door no longer blocks its tile.
    if state.has_component(request.door, Solid):
        context.add(RemoveComponent(entity=request.door, component_type=Solid))


# --- Inventory ----------------------------------------------------------------


def resolve_pickup(context: ResolutionContext, request: Pickup) -> None:
    state = context.state
    entity_position = state.position_of(request.entity)
    item_position = state.position_of(request.item)

    if entity_position is None or item_position is None:
        context.reject("entity_not_positioned", request=request)

    if entity_position != item_position:
        context.reject("not_here", request=request)

    inventory = state.get_component(request.entity, Inventory)

    if inventory is None:
        context.reject("no_inventory", request=request)

    context.add(
        SetComponent(
            entity=request.entity,
            component=Inventory(items=inventory.items + (request.item,)),
        )
    )

    # A carried item leaves the grid: drop its Position.
    context.add(RemoveComponent(entity=request.item, component_type=Position))


def resolve_drop(context: ResolutionContext, request: Drop) -> None:
    state = context.state
    inventory = state.get_component(request.entity, Inventory)

    if inventory is None or request.item not in inventory.items:
        context.reject("not_carried", request=request)

    entity_position = state.position_of(request.entity)

    if entity_position is None:
        context.reject("entity_not_positioned", request=request)

    remaining = tuple(i for i in inventory.items if i != request.item)
    context.add(
        SetComponent(entity=request.entity, component=Inventory(items=remaining))
    )

    # The dropped item re-enters the grid on the dropper's tile.
    context.add(SetComponent(entity=request.item, component=entity_position))


# --- Combat -------------------------------------------------------------------


def resolve_attack(context: ResolutionContext, request: Attack) -> None:
    state = context.state
    attacker_position = state.position_of(request.attacker)
    target_position = state.position_of(request.target)

    if attacker_position is None or target_position is None:
        context.reject("entity_not_positioned", request=request)

    if not are_adjacent(attacker_position, target_position):
        context.reject("out_of_range", request=request)

    if not state.has_component(request.target, Health):
        context.reject("invalid_target", request=request)

    context.add(Damage(entity=request.target, amount=DEFAULT_ATTACK_DAMAGE))


# --- Directly requestable changes ---------------------------------------------


def _reject_if_missing(
    context: ResolutionContext, entity: EntityId, request: Request
) -> None:
    if not context.state.exists(entity):
        context.reject("entity_missing", request=request)


def resolve_set_component(
    context: ResolutionContext, request: SetComponent
) -> None:
    _reject_if_missing(context, request.entity, request)
    context.add(request)


def resolve_add_component(
    context: ResolutionContext, request: AddComponent
) -> None:
    _reject_if_missing(context, request.entity, request)

    if context.state.has_component(request.entity, type(request.component)):
        context.reject("component_present", request=request)

    context.add(request)


def resolve_remove_component(
    context: ResolutionContext, request: RemoveComponent
) -> None:
    _reject_if_missing(context, request.entity, request)
    context.add(request)


def resolve_create_entity(
    context: ResolutionContext, request: CreateEntity
) -> None:
    if context.state.exists(request.entity.id):
        context.reject("entity_exists", request=request)

    context.add(request)


def resolve_destroy_entity(
    context: ResolutionContext, request: DestroyEntity
) -> None:
    _reject_if_missing(context, request.entity, request)
    context.add(request)


def resolve_damage(context: ResolutionContext, request: Damage) -> None:
    _reject_if_missing(context, request.entity, request)

    if not context.state.has_component(request.entity, Health):
        context.reject("invalid_target", request=request)

    context.add(request)


# --- Registry assembly --------------------------------------------------------


def register_default_resolvers(registry: ResolverRegistry) -> None:
    """Register every V1 resolver in one place."""

    registry.register(Move, resolve_move)
    registry.register(Teleport, resolve_teleport)
    registry.register(Swap, resolve_swap)
    registry.register(Wait, resolve_wait)
    registry.register(Open, resolve_open)
    registry.register(Pickup, resolve_pickup)
    registry.register(Drop, resolve_drop)
    registry.register(Attack, resolve_attack)

    # Directly requestable changes (the explicit V1 whitelist).
    registry.register(SetComponent, resolve_set_component)
    registry.register(AddComponent, resolve_add_component)
    registry.register(RemoveComponent, resolve_remove_component)
    registry.register(CreateEntity, resolve_create_entity)
    registry.register(DestroyEntity, resolve_destroy_entity)
    registry.register(Damage, resolve_damage)


def default_registry() -> ResolverRegistry:
    registry = ResolverRegistry()
    register_default_resolvers(registry)

    return registry
