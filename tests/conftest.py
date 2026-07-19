"""Shared test helpers for building small worlds."""

from gridlab import Entity, EntityId, State, WORLD, default_engine
from gridlab import TurnNumber


def new_state(with_world: bool = False) -> State:
    """A fresh state, optionally carrying a WORLD entity with a turn counter."""

    state = State()

    if with_world:
        state.add_entity(Entity.create(WORLD, TurnNumber(0)))

    return state


def add(state: State, name: str, *components) -> EntityId:
    """Create and index an entity, returning its id."""

    entity_id = EntityId(name)
    state.add_entity(Entity.create(entity_id, *components))

    return entity_id


def reaction_engine():
    """An engine with default resolvers/reactions and no outcome rules."""

    return default_engine([])
