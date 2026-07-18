"""Observation construction: privileged state → agent-visible structured data.

The observer is the boundary that keeps hidden causal properties hidden. Its
policy is explicit data, not a DSL: ``component_fields`` names exactly which
component fields are exposed. A component absent from the policy is invisible
(the agent can't even tell the entity has it); a listed component exposes only
its listed fields. This is how an object stays visible while its mechanics
(switch targets, patrol periods, door keys, ...) remain hidden.
"""

from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING

from gridlab.entity import Kind
from gridlab.types import EntityId, JsonValue, Position
from gridlab.world import WorldState

if TYPE_CHECKING:
    from gridlab.changeset import ChangeSet
    from gridlab.context import TurnContext


@dataclass(frozen=True)
class ObservedEntity:
    id: EntityId
    position: Position | None
    components: dict[str, dict[str, JsonValue]]
    # An entity's Kind is visible identity, not a hidden mechanic, so it is
    # surfaced directly rather than gated behind the component_fields policy.
    kind: str | None = None


@dataclass(frozen=True)
class Observation:
    width: int
    height: int
    turn: int
    player_id: EntityId
    terrain: tuple[tuple[str, ...], ...]
    entities: tuple[ObservedEntity, ...]
    globals: dict[str, JsonValue]


def _to_json(value: object) -> JsonValue:
    """Convert an exposed field value into a stable, serializable form."""
    if isinstance(value, Enum):
        return value.name
    if isinstance(value, Position):
        return [value.x, value.y]
    if isinstance(value, (set, frozenset)):
        return sorted(_to_json(v) for v in value)
    if isinstance(value, (list, tuple)):
        return [_to_json(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _to_json(v) for k, v in value.items()}
    if isinstance(value, (bool, int, float, str)) or value is None:
        return value

    # Unknown types are stringified rather than leaked raw, keeping observations
    # serializable and deterministic.
    return str(value)


class Observer:
    def __init__(
        self,
        component_fields: dict[type, tuple[str, ...]] | None = None,
        *,
        expose_globals: tuple[str, ...] = (),
        local_radius: int | None = None,
    ) -> None:
        self.component_fields = dict(component_fields or {})
        self.expose_globals = expose_globals
        self.local_radius = local_radius

    def _visible(self, player_pos: Position | None, pos: Position | None) -> bool:
        if self.local_radius is None:
            return True
        if pos is None or player_pos is None:
            return False

        # Chebyshev radius (a square window around the player).
        return (
            abs(pos.x - player_pos.x) <= self.local_radius
            and abs(pos.y - player_pos.y) <= self.local_radius
        )

    def observe(
        self,
        world: WorldState,
        changes: "ChangeSet | None" = None,
        context: "TurnContext | None" = None,
    ) -> Observation:
        # An observation is currently a pure function of ``world``. ``changes``
        # and ``context`` are reserved for a future "perceptible deltas" feature
        # (DESIGN §20) and are ignored today.
        player_pos = world.player().position

        observed: list[ObservedEntity] = []
        for eid in sorted(world.entities):
            entity = world.entities[eid]
            if not self._visible(player_pos, entity.position):
                continue

            components: dict[str, dict[str, JsonValue]] = {}
            for component_type, fields in self.component_fields.items():
                instance = entity.maybe(component_type)
                if instance is None:
                    continue

                components[component_type.__name__] = {
                    field: _to_json(getattr(instance, field)) for field in fields
                }

            kind = entity.maybe(Kind)
            observed.append(
                ObservedEntity(
                    eid, entity.position, components, kind=kind.name if kind else None
                )
            )

        terrain = tuple(
            tuple(world.terrain_at(Position(x, y)).kind for x in range(world.width))
            for y in range(world.height)
        )
        globals_view = {key: world.globals.get(key) for key in self.expose_globals}

        return Observation(
            width=world.width,
            height=world.height,
            turn=world.turn,
            player_id=world.player_id,
            terrain=terrain,
            entities=tuple(observed),
            globals=globals_view,
        )
