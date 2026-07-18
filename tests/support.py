"""Shared builders for constructing small worlds in tests."""

from collections.abc import Iterable

from gridlab.entity import Entity, Solid
from gridlab.proposals import ActionProposal, Movement
from gridlab.types import EntityId, Position
from gridlab.world import WorldState, make_terrain  # noqa: F401  (re-exported for tests)


def solid(eid: EntityId, pos: Position) -> Entity:
    return Entity(eid, pos, {Solid: Solid()})


def nonsolid(eid: EntityId, pos: Position) -> Entity:
    return Entity(eid, pos, {})


def world(
    width: int,
    height: int,
    entities: Iterable[Entity],
    walls: Iterable[Position] = (),
    player_id: EntityId | None = None,
) -> WorldState:
    entity_map = {e.id: e for e in entities}
    if player_id is None:
        player_id = min(entity_map)
    return WorldState(
        width=width,
        height=height,
        terrain=make_terrain(width, height, walls),
        entities=entity_map,
        player_id=player_id,
    )


def move(entity: Entity, destination: Position) -> Movement:
    assert entity.position is not None
    return Movement(entity.id, entity.position, destination)


def proposal(
    pid: int,
    owner: Entity,
    movements: Iterable[Movement] = (),
    *,
    priority: int = 0,
    overrides: Iterable[EntityId] = (),
    effects: Iterable[object] = (),
) -> ActionProposal:
    return ActionProposal(
        id=pid,
        owner_id=owner.id,
        movements=list(movements),
        effects=list(effects),  # type: ignore[arg-type]
        priority=priority,
        occupancy_overrides=set(overrides),
    )
